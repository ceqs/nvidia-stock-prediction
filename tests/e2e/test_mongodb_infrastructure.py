"""Opt-in real MongoDB acceptance tests in a unique, disposable Compose project.

No fixtures are inserted into the development database. The test owns only its
randomly named project and its project-scoped volume. No new Python dependencies.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
import uuid

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / 'tests/integration/mongodb-fixtures.js'
pytestmark = pytest.mark.skipif(os.environ.get('RUN_MONGODB_TESTS') != '1',
                                reason='set RUN_MONGODB_TESTS=1 for isolated real MongoDB tests')
COLLECTIONS = ['silver_market_prices', 'silver_sec_filings', 'silver_announcements',
               'gold_daily_summary', 'gold_market_reactions', 'etl_batches',
               'etl_processed_files', 'etl_errors']


class MongoProject:
    def __init__(self, directory):
        self.project = 'mongo-qa-' + uuid.uuid4().hex[:12]
        self.env = os.environ.copy()
        self.passwords = [secrets.token_urlsafe(32) for _ in range(3)]
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        settings = {
            'MONGO_INITDB_ROOT_USERNAME': 'qa_admin',
            'MONGO_INITDB_ROOT_PASSWORD': self.passwords[0],
            'MONGODB_TRANSFORMER_USERNAME': 'qa_transformer',
            'MONGODB_TRANSFORMER_PASSWORD': self.passwords[1],
            'MONGODB_DASHBOARD_USERNAME': 'qa_dashboard',
            'MONGODB_DASHBOARD_PASSWORD': self.passwords[2],
            'MONGODB_PORT': str(port),
            'SEC_USER_AGENT': '',
        }
        self.env.update(settings)
        env_file = directory / '.env'
        env_file.write_text('\n'.join(f'{k}={v}' for k, v in settings.items()) + '\n')
        env_file.chmod(0o600)
        self.command = ['docker', 'compose', '--project-name', self.project,
                        '--env-file', str(env_file), '-f', str(ROOT / 'docker-compose.yml')]

    def run(self, args, *, script=None, check=True, timeout=180):
        result = subprocess.run(self.command + args, cwd=ROOT, env=self.env,
                                input=script, capture_output=True, text=True, timeout=timeout)
        if check and result.returncode:
            # Never include environment or unredacted connection errors in reports.
            output = result.stdout + result.stderr
            for password in self.passwords:
                output = output.replace(password, '<redacted>')
            pytest.fail(f'Docker command failed ({result.returncode}): {output}')
        return result

    def js(self, body, role='admin', fixtures=True):
        credentials = {'admin': ('MONGO_INITDB_ROOT', 'admin'),
                       'transformer': ('MONGODB_TRANSFORMER', 'nvidia_analytics'),
                       'dashboard': ('MONGODB_DASHBOARD', 'nvidia_analytics')}
        prefix, auth_db = credentials[role]
        program = f'''
const connection = new Mongo('mongodb://127.0.0.1:27017');
if (!connection.getDB('{auth_db}').auth(process.env.{prefix}_USERNAME, process.env.{prefix}_PASSWORD)) throw new Error('Authentication failed');
const target = connection.getDB('nvidia_analytics');
'''
        if fixtures:
            program += FIXTURES.read_text()
        program += '\n' + body + '\nprint("QA_OK");\n'
        result = self.run(['exec', '-T', 'mongodb', 'mongosh', '--quiet', '--nodb', '/dev/stdin'], script=program)
        assert 'QA_OK' in result.stdout, 'mongosh did not confirm the assertions'
        return result.stdout

    def wait_healthy(self):
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            result = self.run(['ps', '--format', 'json', 'mongodb'])
            raw = result.stdout.strip()
            rows = json.loads(raw) if raw.startswith('[') else [json.loads(line) for line in raw.splitlines() if line]
            if rows and rows[0].get('Health') == 'healthy':
                return rows[0]
            time.sleep(2)
        pytest.fail('Isolated MongoDB did not become healthy within 180 seconds')


@pytest.fixture(scope='module')
def mongo(tmp_path_factory):
    project = MongoProject(tmp_path_factory.mktemp('mongodb-qa'))
    try:
        project.run(['config', '--quiet'])
        project.run(['up', '-d', 'mongodb'], timeout=300)
        project.wait_healthy()
        yield project
    finally:
        # Only this newly generated test project and its own named volume.
        project.run(['down', '--volumes', '--remove-orphans'], check=True)


def test_startup_health_database_collections_and_arm64(mongo):
    state = mongo.wait_healthy()
    assert state['Service'] == 'mongodb'
    mongo.js('''
const expected = ['silver_market_prices','silver_sec_filings','silver_announcements','gold_daily_summary','gold_market_reactions','etl_batches','etl_processed_files','etl_errors'];
assert.eq(expected.slice().sort(), target.getCollectionNames().filter(x => !x.startsWith('system.')).sort());
assert.eq('aarch64', connection.getDB('admin').runCommand({buildInfo:1}).buildEnvironment.target_arch);
for (const name of expected) {
 const info = target.getCollectionInfos({name})[0];
 assert.eq('strict', info.options.validationLevel);
 assert.eq('error', info.options.validationAction);
 assert(info.options.validator.$jsonSchema, 'Missing BSON schema: '+name);
}
''')


@pytest.mark.parametrize('collection', COLLECTIONS)
def test_valid_document_accepted_and_invalid_document_rejected(mongo, collection):
    mongo.js(f'''
const name = {json.dumps(collection)};
const valid = fixture(name, 'valid-' + name);
assert.commandWorked(target.runCommand({{insert:name, documents:[valid]}}));
const invalid = fixture(name, 'invalid-' + name);
invalid._id = {{invalid:'object-id-instead-of-string'}};
const result = target.runCommand({{insert:name, documents:[invalid]}});
assert(result.writeErrors && result.writeErrors[0].code === 121, 'Expected schema validation failure');
const missing=fixture(name,'missing-'+name);
const required=name.startsWith('silver_')?'source':name.startsWith('gold_')?'generation_id':name==='etl_batches'?'kind':name==='etl_processed_files'?'sha256':'error_fingerprint';
delete missing[required];
const absent=target.runCommand({{insert:name,documents:[missing]}});
assert(absent.writeErrors && absent.writeErrors[0].code===121,'Required field was not enforced');
const raw=fixture(name,'raw-payload-'+name); raw.original_payload='must remain in filesystem Bronze';
const extra=target.runCommand({{insert:name,documents:[raw]}});
assert(extra.writeErrors && extra.writeErrors[0].code===121,'Unexpected raw payload field accepted');
''')


def test_nullable_optional_fields_and_preserved_anomalies(mongo):
    mongo.js('''
const sec = fixture('silver_sec_filings', 'nullable-sec');
sec.report_date=null; sec.is_xbrl_numeric=null; sec.items_raw='malformed optional value';
sec.item_codes=null; sec.quality_flags=['INVALID_ITEM_CODES'];
assert.commandWorked(target.runCommand({insert:'silver_sec_filings',documents:[sec]}));
for (const subtitle of [null,'']) {
 const doc=fixture('silver_announcements','subtitle-'+String(subtitle)); doc.subtitle=subtitle;
 assert.commandWorked(target.runCommand({insert:'silver_announcements',documents:[doc]}));
 assert.eq(doc.source_modified_at, target.silver_announcements.findOne({_id:doc._id}).source_modified_at);
}
''')


@pytest.mark.parametrize('collection', COLLECTIONS)
def test_business_unique_indexes_reject_duplicate_identity(mongo, collection):
    mongo.js(f'''
const name={json.dumps(collection)};
const original=fixture(name,'unique-'+name);
assert.commandWorked(target.runCommand({{insert:name,documents:[original]}}));
const duplicate=Object.assign({{}},original,{{_id:'duplicate-'+name}});
if (name === 'etl_batches') duplicate._id=original._id;
const result=target.runCommand({{insert:name,documents:[duplicate]}});
assert(result.writeErrors && result.writeErrors[0].code===11000, 'Expected database duplicate-key rejection');
''')


def test_different_transformation_version_is_independent(mongo):
    mongo.js('''
const first=fixture('etl_processed_files','version-one');
assert.commandWorked(target.runCommand({insert:'etl_processed_files',documents:[first]}));
const second=Object.assign({},first,{_id:'version-two',processing_id:'version-two',transformation_version:'silver-v2'});
assert.commandWorked(target.runCommand({insert:'etl_processed_files',documents:[second]}));
''')


def test_unauthenticated_and_wrong_password_access_denied(mongo):
    mongo.js('''
const anonymous=new Mongo('mongodb://127.0.0.1:27017');
assert.denied(()=>anonymous.getDB('nvidia_analytics').runCommand({find:'gold_daily_summary',filter:{}}));
let denied=false;
try { denied=!anonymous.getDB('admin').auth(process.env.MONGO_INITDB_ROOT_USERNAME,'definitely-invalid-qa-password'); }
catch(error) { denied=error.code===18 || /Authentication failed/i.test(error.message); }
assert(denied,'Wrong password unexpectedly authenticated');
''')


def test_transformer_access_is_collection_scoped_without_administration(mongo):
    mongo.js('''
for (const name of ['silver_market_prices','silver_sec_filings','silver_announcements','gold_daily_summary','gold_market_reactions','etl_batches','etl_processed_files','etl_errors']) {
 const doc=fixture(name,'transformer-'+name);
 assert.commandWorked(target.runCommand({insert:name,documents:[doc]}));
 assert.commandWorked(target.runCommand({find:name,filter:{_id:doc._id}}));
 assert.commandWorked(target.runCommand({update:name,updates:[{q:{_id:doc._id},u:{$set:{_id:doc._id}}}]}));
 assert.denied(()=>target.runCommand({delete:name,deletes:[{q:{_id:doc._id},limit:1}]}));
}
assert.denied(()=>target.runCommand({create:'not_approved'}));
assert.denied(()=>target.runCommand({collMod:'silver_market_prices',validationLevel:'off'}));
assert.denied(()=>target.runCommand({drop:'silver_market_prices'}));
assert.denied(()=>target.runCommand({insert:'silver_market_prices',documents:[{_id:'bypass'}],bypassDocumentValidation:true}));
''', role='transformer')


def test_dashboard_reads_only_approved_collections_and_cannot_write(mongo):
    mongo.js('''
for(const name of ['gold_daily_summary','gold_market_reactions','etl_batches','etl_processed_files']) {
 assert.commandWorked(target.runCommand({find:name,filter:{}}));
 assert.denied(()=>target.runCommand({insert:name,documents:[fixture(name,'dashboard-write-'+name)]}));
 assert.denied(()=>target.runCommand({update:name,updates:[{q:{},u:{$set:{status:'FAILED'}}}]}));
 assert.denied(()=>target.runCommand({delete:name,deletes:[{q:{},limit:1}]}));
}
for(const name of ['silver_market_prices','silver_sec_filings','silver_announcements','etl_errors'])
 assert.denied(()=>target.runCommand({find:name,filter:{}}));
''', role='dashboard')


def test_pipeline_pointer_compare_and_set_is_atomic(mongo):
    mongo.js('''
const state=target.etl_batches.findOne({_id:'pipeline-state'});
assert(state && state.kind==='pipeline_state');
const current=state.cas_revision;
let result=target.etl_batches.updateOne({_id:'pipeline-state',cas_revision:current,silver_dirty:false},{$set:{active_gold_generation:'qa-generation'},$inc:{cas_revision:1}});
assert.eq(1,result.modifiedCount);
result=target.etl_batches.updateOne({_id:'pipeline-state',cas_revision:current},{$set:{active_gold_generation:'stale-generation'}});
assert.eq(0,result.matchedCount);
assert.eq('qa-generation',target.etl_batches.findOne({_id:'pipeline-state'}).active_gold_generation);
''', role='transformer')


def test_idempotent_reconcile_and_persistence_after_recreation(mongo):
    mongo.js("assert.commandWorked(target.runCommand({insert:'silver_market_prices',documents:[fixture('silver_market_prices','persistence-sentinel')]})); target.etl_batches.updateOne({_id:'pipeline-state'},{$set:{active_gold_generation:'persistent-qa-generation'}});")
    before = mongo.js("print('COUNTS='+JSON.stringify(Object.fromEntries(target.getCollectionNames().filter(x=>!x.startsWith('system.')).sort().map(n=>[n,target[n].countDocuments({})]))));")
    before_counts = next(x for x in before.splitlines() if x.startswith('COUNTS='))
    for _ in range(2):
        mongo.run(['exec','-T','mongodb','mongosh','--quiet','--nodb','/opt/nvidia-mongodb/reconcile.js'])
    mongo.run(['up','-d','--force-recreate','mongodb'])
    mongo.wait_healthy()
    after = mongo.js("print('COUNTS='+JSON.stringify(Object.fromEntries(target.getCollectionNames().filter(x=>!x.startsWith('system.')).sort().map(n=>[n,target[n].countDocuments({})])))); assert.eq('persistent-qa-generation',target.etl_batches.findOne({_id:'pipeline-state'}).active_gold_generation);")
    assert next(x for x in after.splitlines() if x.startswith('COUNTS=')) == before_counts


def test_reconciliation_restores_missing_index_and_validator(mongo):
    mongo.js('''
const index=target.silver_market_prices.getIndexes().find(i=>i.unique && i.key.symbol===1 && i.key.session===1);
assert(index,'Required market unique index absent');
assert.commandWorked(target.runCommand({dropIndexes:'silver_market_prices',index:index.name}));
assert.commandWorked(target.runCommand({collMod:'silver_market_prices',validator:{},validationLevel:'off'}));
''')
    mongo.run(['exec','-T','mongodb','mongosh','--quiet','--nodb','/opt/nvidia-mongodb/reconcile.js'])
    mongo.js('''
assert(target.silver_market_prices.getIndexes().some(i=>i.unique && i.key.symbol===1 && i.key.session===1));
const info=target.getCollectionInfos({name:'silver_market_prices'})[0];
assert.eq('strict',info.options.validationLevel); assert(info.options.validator.$jsonSchema);
''')


def test_required_index_inventory(mongo):
    mongo.js('''
const expected={
 silver_market_prices:[{symbol:1,session:1}],
 silver_sec_filings:[{cik:1,accession_number:1}],
 silver_announcements:[{source:1,identity_key:1}],
 gold_daily_summary:[{generation_id:1,symbol:1,session:1}],
 gold_market_reactions:[{generation_id:1,event_source:1,event_id:1,window_id:1}],
 etl_processed_files:[{source:1,sha256:1,transformation_version:1}],
 etl_errors:[{execution_id:1,error_fingerprint:1}],
 etl_batches:[{_id:1}]
};
for(const [name,keys] of Object.entries(expected)) for(const key of keys)
 assert(target[name].getIndexes().some(i=>(i.unique || i.name==='_id_') && EJSON.stringify(i.key)===EJSON.stringify(key)), 'Missing unique index: '+name);
''')


def test_conflicting_index_reconciliation_fails_without_deleting_data(mongo):
    mongo.js('''
assert.commandWorked(target.runCommand({insert:'silver_market_prices',documents:[fixture('silver_market_prices','conflict-sentinel')]}));
const index=target.silver_market_prices.getIndexes().find(i=>i.unique && i.key.symbol===1 && i.key.session===1);
assert(index);
assert.commandWorked(target.runCommand({dropIndexes:'silver_market_prices',index:index.name}));
target.silver_market_prices.createIndex({symbol:1,session:1},{name:'qa_conflicting_index',unique:false});
''')
    try:
        result = mongo.run(['exec','-T','mongodb','mongosh','--quiet','--nodb',
                            '/opt/nvidia-mongodb/reconcile.js'], check=False)
        assert result.returncode != 0, 'Conflicting index unexpectedly reconciled silently'
        assert 'MONGODB_INDEX_CONFLICT' in result.stdout + result.stderr
        mongo.js("assert(target.silver_market_prices.getIndexes().some(i=>i.name==='qa_conflicting_index')); assert(target.silver_market_prices.findOne({_id:'conflict-sentinel'}));")
    finally:
        mongo.js("assert.commandWorked(target.runCommand({dropIndexes:'silver_market_prices',index:'qa_conflicting_index'}));")
        mongo.run(['exec','-T','mongodb','mongosh','--quiet','--nodb','/opt/nvidia-mongodb/reconcile.js'])
