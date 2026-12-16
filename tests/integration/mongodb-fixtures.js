/* Independent synthetic BSON fixtures; no real records, credentials or payloads.
 * Loaded by the opt-in isolated MongoDB suite, never development initialization.
 */
function assert(value, message='Assertion failed') { if (!value) throw new Error(message); }
assert.eq = (expected, actual) => assert(EJSON.stringify(expected)===EJSON.stringify(actual), 'Expected values to match');
assert.commandWorked = result => assert(result.ok===1 && !result.writeErrors?.length && !result.writeConcernError, 'Expected successful database command: '+EJSON.stringify(result));
assert.denied = operation => {
 let code;
 try { const result=operation(); code=result.code; }
 catch(error) { code=error.code; }
 assert(code===13, 'Expected Unauthorized code 13');
};
function fixture(name, seed) {
 const digest=require('crypto').createHash('sha256').update(seed).digest('hex');
 const number=parseInt(digest.slice(0,6),16);
 const day=new Date(Date.UTC(2020,0,1)+(number%20000)*86400000).toISOString().slice(0,10);
 const timestamp=new Date('2026-12-16T12:00:00Z');
 const source=name==='silver_market_prices'?'huggingface':name==='silver_sec_filings'?'sec':'nvidia';
 const common={_id:seed,schema_version:'1.0',transformation_version:'silver-v1',silver_generation:'silver-qa',normalized_hash:digest,revision:NumberLong('1'),created_at:timestamp,updated_at:timestamp,quality_flags:[],processing_id:'processing-'+seed,source,symbol:'NVDA',source_sha256:digest,source_extracted_at:timestamp,bronze_locator:{},transformation_run_id:'execution-qa'};
 const lineage={build_execution_id:'gold-qa',input_fingerprint:digest,silver_generation:'silver-qa',silver_revision:NumberLong('1'),transformation_version:'silver-v1'};
 const gold={_id:seed,generation_id:'gold-qa',symbol:'NVDA',calculation_version:'gold-v1',calendar_version:'NASDAQ-5.7.2',built_at:timestamp,lineage,quality_flags:[]};
 switch(name) {
 case 'silver_market_prices': return {...common,session:day,open:Double(10),high:Double(12),low:Double(9),close:Double(11),adjusted_close:Double(10.9),volume:NumberLong('747707600'),adjustment_provenance:'synthetic provider fixture'};
 case 'silver_sec_filings': return {...common,cik:'0001045810',accession_number:'0001045810-26-'+String(number%1000000).padStart(6,'0'),form:'8-K',is_amendment:false,filing_date:'2026-11-12',report_date:null,accepted_at:timestamp,primary_document:'synthetic.htm',filing_size_bytes:NumberLong('153008'),is_xbrl:true,is_inline_xbrl:true,is_xbrl_numeric:null,items_raw:null,item_codes:[]};
 case 'silver_announcements': return {...common,identity_key:'https://fixture.invalid/'+seed,title:'Synthetic announcement',canonical_url:'https://fixture.invalid/'+seed,guid:'https://fixture.invalid/'+seed,guid_is_permalink:true,published_at:new Date('2026-11-12T13:48:00Z'),source_modified_at:new Date('2026-11-12T13:57:42Z'),subtitle:null,categories:[],content_ref:{source_sha256:digest,item_index:Int32(0),field:'content'}};
 case 'gold_daily_summary': return {...gold,session:day,close:Double(11),adjusted_close:Double(10.9),volume:NumberLong('100'),price_status:'AVAILABLE',price_change:null,adjusted_return:null,sma5_adjusted:null,sma20_adjusted:null,sma50_adjusted:null,volatility20_annualized:null,sec:{observed_effective_count:Int32(0),total_count:null,coverage:'LIMITED'},announcements:{observed_effective_count:Int32(0),total_count:null,coverage:'LIMITED'},coverage:{}};
 case 'gold_market_reactions': return {...gold,event_source:'nvidia',event_id:seed,window_id:'regular_1_session',event_at:timestamp,timing_bucket:'PRE_OPEN',anchor_session:null,status:'UNMAPPABLE',adjusted_return:null,missing_reason:'Synthetic calendar unavailable',causal_attribution:false};
 case 'etl_batches': return {_id:seed,kind:'execution',stage:'silver',requested_sources:['sec'],transformation_version:'silver-v1',status:'RUNNING',started_at:timestamp,completed_at:null,input_fingerprint:digest,planned_count:Int32(1),succeeded_count:Int32(0),failed_count:Int32(0),skipped_count:Int32(0),extraction_batch_ids:['synthetic-extraction-batch']};
 case 'etl_processed_files': return {_id:seed,processing_id:seed,source:'sec',sha256:digest,transformation_version:'silver-v1',schema_version:'1.0',extraction_batch_id:'synthetic-extraction-batch',file_path:'sec/year=2026/month=12/day=16/synthetic.json',metadata_path:'sec/year=2026/month=12/day=16/synthetic.json.metadata.json',source_url:'https://fixture.invalid/sec.json',file_size_bytes:NumberLong('128'),source_extracted_at:timestamp,state:'COMPLETED',first_seen_at:timestamp,last_attempt_at:timestamp,completed_at:timestamp,attempt_count:Int32(1),first_execution_id:'execution-qa',last_execution_id:'execution-qa',record_count:NumberLong('1'),written_records:NumberLong('1'),rejected_records:NumberLong('0'),superseded_records:NumberLong('0')};
 case 'etl_errors': return {_id:seed,execution_id:'execution-qa',error_fingerprint:digest,stage:'silver',source:'sec',error_code:'OPTIONAL_FIELD_INVALID',severity:'WARNING',retryable:false,message:'Synthetic optional value retained with quality flag',first_seen_at:timestamp,last_seen_at:timestamp,occurrences:Int32(1),processing_id:'processing-qa',extraction_batch_id:'synthetic-extraction-batch'};
 default: throw new Error('Unknown fixture collection');
 }
}
