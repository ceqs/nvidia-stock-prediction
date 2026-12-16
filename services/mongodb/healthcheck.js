// No credentials in process arguments or output; use the least-privileged reader.
try {
  const connection = new Mongo('mongodb://127.0.0.1:27017/?directConnection=true&serverSelectionTimeoutMS=3000');
  const app = connection.getDB('nvidia_analytics');
  if (!app.auth(process.env.MONGODB_DASHBOARD_USERNAME, process.env.MONGODB_DASHBOARD_PASSWORD)) quit(1);
  if (app.runCommand({ping: 1}).ok !== 1) quit(1);
  if (!app.etl_batches.findOne({_id: 'pipeline-state', kind: 'pipeline_state'})) quit(1);
  quit(0);
} catch (_) { quit(1); }
