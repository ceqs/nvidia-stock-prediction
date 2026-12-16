"""Pure source normalization; source payloads remain on disk."""
from dataclasses import dataclass, field
from datetime import date
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit
import hashlib
import json
import math
import re
import duckdb
from bson import Int64
from defusedxml import ElementTree
from transformer.bronze.manifest_reader import utc
from transformer.errors import ProcessingError


def day(value, optional=False):
    if optional and (value is None or value == ''):
        return None
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ProcessingError('INVALID_DATE')
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise ProcessingError('INVALID_DATE') from None


def optional_string(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ProcessingError('INVALID_STRING')
    return value.strip() or None


def required_string(value):
    value = optional_string(value)
    if value is None:
        raise ProcessingError('MISSING_REQUIRED_FIELD')
    return value


def integer(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > 2**63 - 1:
        raise ProcessingError('INVALID_INTEGER')
    return Int64(value)


def boolean(value, optional=False):
    if optional and value is None:
        return None
    if type(value) is not int or value not in (0, 1):
        raise ProcessingError('INVALID_BOOLEAN')
    return bool(value)


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden += 1
        elif not self.hidden:
            self.parts.append(' ')

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.hidden:
            self.hidden -= 1
        elif not self.hidden:
            self.parts.append(' ')

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def clean_text(value):
    if value is None:
        return None
    value = value.strip()
    if value.startswith('<![CDATA[') and value.endswith(']]>'):
        value = value[9:-3]
    parser = TextParser()
    parser.feed(value)
    parser.close()
    return ' '.join(''.join(parser.parts).split()) or None


def normalized_url(value):
    value = required_string(value)
    try:
        parts = urlsplit(value)
        if parts.scheme.lower() != 'https' or not parts.hostname or parts.username or parts.password:
            raise ValueError()
        host = parts.hostname.lower()
        if parts.port and parts.port != 443:
            host += ':' + str(parts.port)
        return urlunsplit(('https', host, parts.path or '/', parts.query, ''))
    except ValueError:
        raise ProcessingError('INVALID_URL') from None


def rss_time(value):
    try:
        return utc(parsedate_to_datetime(required_string(value)).isoformat())
    except (ValueError, TypeError):
        raise ProcessingError('INVALID_TIMESTAMP') from None


def canonical_hash(document):
    def encode(value):
        if hasattr(value, 'isoformat'):
            return value.isoformat()
        raise TypeError()
    payload = {k: v for k, v in document.items() if k not in ('_id', 'bronze_locator', 'content_ref')}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'), default=encode, allow_nan=False).encode()).hexdigest()


@dataclass
class Parsed:
    records: list
    records_read: int
    duplicates: int = 0
    rejected: int = 0
    source_summary: dict = field(default_factory=dict)


def market(snapshot):
    try:
        with duckdb.connect() as connection:
            cursor = connection.execute('SELECT * FROM read_parquet(?, hive_partitioning=false)', [str(snapshot.path)])
            columns = [c[0] for c in cursor.description]
            expected = {'date', 'open', 'high', 'low', 'close', 'adj_close', 'volume'}
            if set(columns) != expected:
                raise ProcessingError('PARQUET_SCHEMA_CHANGED')
            rows = [dict(zip(columns, values)) for values in cursor.fetchall()]
    except ProcessingError:
        raise
    except Exception:
        raise ProcessingError('INVALID_PARQUET') from None
    if rows:
        import pandas_market_calendars as mcal
        sessions = [day(row['date']) for row in rows]
        expected = set(mcal.get_calendar('NASDAQ').schedule(start_date=min(sessions), end_date=max(sessions)).index.strftime('%Y-%m-%d'))
        if set(sessions) - expected:
            raise ProcessingError('UNEXPECTED_MARKET_SESSION', len(set(sessions) - expected))
    result = []
    for row in rows:
        session = day(row['date'])
        values = {}
        for source, target in [('open', 'open'), ('high', 'high'), ('low', 'low'), ('close', 'close'), ('adj_close', 'adjusted_close')]:
            value = row[source]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ProcessingError('INVALID_MARKET_PRICE', 1)
            values[target] = float(value)
        if not values['low'] <= min(values['open'], values['close']) <= max(values['open'], values['close']) <= values['high']:
            raise ProcessingError('INVALID_OHLC', 1)
        volume = integer(row['volume'])
        result.append({'_id': f'market:NVDA:{session}', 'symbol': 'NVDA', 'source': 'huggingface', 'session': session,
            **values, 'volume': volume, 'adjustment_provenance': 'AmirTrader/YahooFinance:adj_close',
            'quality_flags': ['ZERO_VOLUME'] if volume == 0 else [], 'bronze_locator': {'date': session}})
    return result


def sec(snapshot):
    try:
        source = json.loads(snapshot.path.read_bytes())
        cik = str(source['cik']).zfill(10)
        recent = source['filings']['recent']
        required = ['accessionNumber', 'filingDate', 'reportDate', 'acceptanceDateTime', 'act', 'form', 'fileNumber', 'filmNumber', 'items', 'size', 'isXBRL', 'isInlineXBRL', 'primaryDocument', 'primaryDocDescription']
        if cik != '0001045810' or not all(k in recent for k in required):
            raise ValueError()
        if not all(isinstance(v, list) for v in recent.values()) or len({len(v) for v in recent.values()}) != 1:
            raise ProcessingError('SEC_ARRAY_LENGTH_MISMATCH')
    except ProcessingError:
        raise
    except Exception:
        raise ProcessingError('INVALID_SEC_STRUCTURE') from None
    result = []
    for index in range(len(recent['accessionNumber'])):
        row = {k: values[index] for k, values in recent.items()}
        accession = required_string(row['accessionNumber'])
        if not re.fullmatch(r'\d{10}-\d{2}-\d{6}', accession):
            raise ProcessingError('INVALID_ACCESSION', 1)
        form = required_string(row['form'])
        filing_date, report_date = day(row['filingDate']), day(row['reportDate'], optional=True)
        flags = []
        if report_date and report_date > filing_date:
            flags.append('REPORT_DATE_AFTER_FILING_DATE')
        raw_items = optional_string(row['items'])
        item_codes = [] if raw_items is None else [x.strip() for x in raw_items.split(',')]
        if any(not re.fullmatch(r'\d+\.\d{2}', x) for x in item_codes):
            flags.append('INVALID_ITEM_CODES')
            item_codes = None
        inline, xbrl = boolean(row['isInlineXBRL']), boolean(row['isXBRL'])
        if inline and not xbrl:
            raise ProcessingError('INCONSISTENT_XBRL_FLAGS', 1)
        document = {'_id': f'sec:{cik}:{accession}', 'symbol': 'NVDA', 'source': 'sec', 'cik': cik,
            'accession_number': accession, 'form': form, 'is_amendment': form.endswith('/A'),
            'filing_date': filing_date, 'report_date': report_date, 'accepted_at': utc(row['acceptanceDateTime']),
            'primary_document': required_string(row['primaryDocument']), 'filing_size_bytes': integer(row['size']),
            'is_xbrl': xbrl, 'is_inline_xbrl': inline, 'is_xbrl_numeric': boolean(row.get('isXBRLNumeric'), optional=True),
            'items_raw': raw_items, 'item_codes': item_codes, 'core_type': optional_string(row.get('core_type')),
            'quality_flags': flags, 'bronze_locator': {'array_index': index, 'accessionNumber': accession}}
        for field, target in [('act','act'), ('fileNumber','file_number'), ('filmNumber','film_number'), ('primaryDocDescription','primary_document_description')]:
            document[target] = optional_string(row[field])
        result.append(document)
    return result


def announcements(snapshot):
    try:
        root = ElementTree.parse(snapshot.path).getroot()
        channel = root.find('channel')
        if root.tag != 'rss' or root.get('version') != '2.0' or channel is None:
            raise ValueError()
    except Exception:
        raise ProcessingError('INVALID_RSS_STRUCTURE') from None
    result = []
    for index, item in enumerate(channel.findall('item')):
        guid = optional_string(item.findtext('guid'))
        guid_node = item.find('guid')
        permalink = guid_node is not None and guid_node.get('isPermaLink', 'true').lower() == 'true'
        link = normalized_url(item.findtext('link'))
        identity = normalized_url(guid) if guid and permalink and urlsplit(guid).scheme.lower() == 'https' else (guid or link)
        published = rss_time(item.findtext('pubDate'))
        modified = rss_time(item.findtext('modDate')) if optional_string(item.findtext('modDate')) else None
        flags = []
        if modified is not None and modified < published:
            flags.append('MODIFICATION_BEFORE_PUBLICATION')
        media = []
        enclosures = []
        for element, destination, size_field in [(e, media, 'fileSize') for e in item.findall('{http://search.yahoo.com/mrss/}content')] + [(e,enclosures,'length') for e in item.findall('enclosure')]:
            try:
                size = integer(int(element.get(size_field))) if element.get(size_field) else None
            except (ValueError, ProcessingError):
                size = None
                flags.append('INVALID_MEDIA_SIZE')
            try:
                media_url = normalized_url(element.get('url'))
            except ProcessingError:
                flags.append('INVALID_MEDIA_URL')
                continue
            destination.append({'url': media_url, 'mime_type': optional_string(element.get('type')), 'size_bytes': size})
        if item.find('relatedPages') is not None and list(item.find('relatedPages')):
            raise ProcessingError('RSS_RELATED_PAGES_SCHEMA_CHANGED')
        content = clean_text(item.findtext('content')) or ''
        result.append({'_id': 'nvidia:' + hashlib.sha256(identity.encode()).hexdigest(), 'source': 'nvidia', 'symbol': 'NVDA',
            'identity_key': identity, 'guid': guid, 'guid_is_permalink': permalink if guid else None,
            'title': required_string(clean_text(item.findtext('title'))), 'subtitle': clean_text(item.findtext('subtitle')),
            'canonical_url': link, 'source_url': item.findtext('link'), 'published_at': published,
            'source_modified_at': modified, 'description': clean_text(item.findtext('description')),
            'categories': list(dict.fromkeys(x.text.strip() for x in item.findall('categories/category') if x.text and x.text.strip())),
            'content_type': optional_string(item.findtext('contentType')), 'content_hash': hashlib.sha256(content.encode()).hexdigest(),
            'content_ref': {'source_sha256': snapshot.metadata['sha256'], 'item_index': index, 'field': 'content'},
            'related_pages': [], 'media': media, 'enclosures': enclosures, 'quality_flags': sorted(set(flags)),
            'bronze_locator': {'item_index': index, 'guid': guid or identity}})
    return result


def source_summary(snapshot):
    if snapshot.source == 'huggingface':
        with duckdb.connect() as connection:
            cursor = connection.execute('SELECT * FROM read_parquet(?, hive_partitioning=false) LIMIT 0', [str(snapshot.path)])
            return {'parquet_schema': {column[0]: str(column[1]) for column in cursor.description}}
    if snapshot.source == 'sec':
        data = json.loads(snapshot.path.read_bytes())
        issuer = {'cik': str(data['cik']).zfill(10)}
        for original, target in [('name','name'),('sic','sic'),('sicDescription','sic_description'),('entityType','entity_type')]:
            if data.get(original) is not None:
                value = str(data[original]).strip()
                if value:
                    issuer[target] = value
        references = []
        for entry in data['filings'].get('files', []):
            references.append({'name':required_string(entry['name']), 'filingCount':integer(entry['filingCount']),
                'filingFrom':day(entry['filingFrom']), 'filingTo':day(entry['filingTo'])})
        return {'issuer':issuer, 'historical_files':references}
    channel = ElementTree.parse(snapshot.path).getroot().find('channel')
    values = {name:clean_text(channel.findtext(name)) for name in ['title','link','description','language','generator']}
    for name in ['pubDate','lastBuildDate']:
        value = optional_string(channel.findtext(name))
        values[name] = rss_time(value) if value else None
    return {'channel': values, 'format_version':'2.0'}


def transform_snapshot(snapshot):
    try:
        rows = {'huggingface': market, 'sec': sec, 'nvidia': announcements}[snapshot.source](snapshot)
        if len(rows) != snapshot.metadata['record_count']:
            raise ProcessingError('RECORD_COUNT_MISMATCH')
        seen, result, duplicates = {}, [], 0
        for row in rows:
            hashed = canonical_hash(row)
            if row['_id'] in seen:
                if seen[row['_id']] != hashed:
                    raise ProcessingError('CONFLICTING_SOURCE_DUPLICATE', 1)
                duplicates += 1
                continue
            seen[row['_id']] = hashed
            result.append(row)
        return Parsed(result, len(rows), duplicates, source_summary=source_summary(snapshot))
    except ProcessingError:
        raise
    except Exception:
        raise ProcessingError('INVALID_SOURCE_RECORD', 1) from None
