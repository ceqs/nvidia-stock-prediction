/* Repeatable administrative reconciliation. Never drops data or indexes. */
(() => {
  const fail = code => { throw new Error(code); };
  const env = process.env;
  const required = ['MONGO_INITDB_ROOT_USERNAME', 'MONGO_INITDB_ROOT_PASSWORD', 'MONGODB_TRANSFORMER_USERNAME', 'MONGODB_TRANSFORMER_PASSWORD', 'MONGODB_DASHBOARD_USERNAME', 'MONGODB_DASHBOARD_PASSWORD'];
  for (const key of required) if (!env[key] || !env[key].trim()) fail('MONGODB_CONFIGURATION_MISSING_' + key);
  if (env.MONGODB_TRANSFORMER_USERNAME === env.MONGODB_DASHBOARD_USERNAME || env.MONGODB_TRANSFORMER_USERNAME === env.MONGO_INITDB_ROOT_USERNAME || env.MONGODB_DASHBOARD_USERNAME === env.MONGO_INITDB_ROOT_USERNAME) fail('MONGODB_USERNAMES_MUST_DIFFER');
  load('/opt/nvidia-mongodb/definitions.js');
  const spec = globalThis.NVIDIA_MONGODB;
  const connection = globalThis.NVIDIA_MONGODB_BOOTSTRAP ? db.getMongo() : new Mongo('mongodb://127.0.0.1:27017/?directConnection=true');
  const admin = connection.getDB('admin');
  // Authenticating also works on the official image's temporary auth-disabled server.
  if (!admin.auth(env.MONGO_INITDB_ROOT_USERNAME, env.MONGO_INITDB_ROOT_PASSWORD)) fail('MONGODB_ADMIN_AUTHENTICATION_FAILED');
  const app = connection.getDB(spec.database);
  const checked = (result, code) => { if (!result || result.ok !== 1) fail(code); return result; };
  const same = (left, right) => JSON.stringify(left) === JSON.stringify(right);
  // Preflight every existing index before changing collection validators.
  for (const definition of spec.collections) {
    if (!app.getCollectionNames().includes(definition.name)) continue;
    const existing = app.getCollection(definition.name).getIndexes();
    for (const wanted of definition.indexes) {
      const current = existing.find(i => i.name === wanted.name || same(i.key, wanted.key));
      if (current && (!same(current.key, wanted.key) || current.name !== wanted.name || Boolean(current.unique) !== Boolean(wanted.unique) || !same(current.partialFilterExpression || null, wanted.partialFilterExpression || null) || current.sparse || current.expireAfterSeconds !== undefined || current.hidden || current.collation)) fail('MONGODB_INDEX_CONFLICT_' + definition.name + '_' + wanted.name);
    }
  }
  for (const definition of spec.collections) {
    if (app.getCollectionNames().includes(definition.name)) checked(app.runCommand({collMod: definition.name, validator: definition.validator, validationLevel: 'strict', validationAction: 'error'}), 'MONGODB_SCHEMA_RECONCILIATION_FAILED_' + definition.name);
    else checked(app.createCollection(definition.name, {validator: definition.validator, validationLevel: 'strict', validationAction: 'error'}), 'MONGODB_COLLECTION_CREATION_FAILED_' + definition.name);
    for (const {key, ...options} of definition.indexes) app.getCollection(definition.name).createIndex(key, options);
  }
  for (const role of spec.roles) {
    if (app.getRole(role.role)) app.updateRole(role.role, {privileges: role.privileges, roles: role.roles});
    else app.createRole(role);
  }
  for (const [prefix, role] of [['MONGODB_TRANSFORMER', 'transformer_processor'], ['MONGODB_DASHBOARD', 'dashboard_reader']]) {
    const user = env[prefix + '_USERNAME'];
    const options = {pwd: env[prefix + '_PASSWORD'], roles: [{role, db: spec.database}]};
    if (app.getUser(user)) app.updateUser(user, options);
    else app.createUser({user, ...options});
  }
  app.etl_batches.updateOne({_id: 'pipeline-state'}, {$setOnInsert: spec.initialPipelineState()}, {upsert: true});
  // Additive backfill only: never clear a pending Gold refresh or change publication.
  app.etl_batches.updateOne({_id: 'pipeline-state', gold_refresh_pending: {$exists: false}}, {$set: {gold_refresh_pending: false}});
  app.etl_batches.updateOne({_id: 'pipeline-state', recovery_execution_id: {$exists: false}}, {$set: {recovery_execution_id: null}});
  print('MongoDB reconciliation completed: contract ' + spec.contractVersion + ', database ' + spec.database + ', collections ' + spec.collections.length + '.');
})();
