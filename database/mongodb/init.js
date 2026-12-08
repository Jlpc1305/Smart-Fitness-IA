use('smart_fitness_ai');
db.createCollection('ai_sessions');
db.createCollection('ai_inference_results');
db.createCollection('pose_sessions');
db.createCollection('pose_frames');
db.ai_sessions.createIndex({ id_usuario: 1, fecha_ultima_actividad: -1 });
db.ai_inference_results.createIndex({ id_usuario: 1, tipo_proceso: 1, fecha: -1 });
db.pose_sessions.createIndex({ id_entrenamiento: 1, id_ejercicio: 1, fecha: -1 });
db.pose_frames.createIndex({ pose_session_id: 1, frame_index: 1 });
