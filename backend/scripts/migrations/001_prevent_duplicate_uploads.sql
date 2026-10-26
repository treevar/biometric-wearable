-- Store the batch ID created by the wearable so retries can be recognized.
ALTER TABLE "UploadBatch"
ADD COLUMN IF NOT EXISTS external_batch_id VARCHAR(96);

-- Give older rows a unique value before making the new column required.
UPDATE "UploadBatch"
SET external_batch_id = 'legacy-' || batch_id
WHERE external_batch_id IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS upload_batch_device_external_id_unique
ON "UploadBatch" (device_id, external_batch_id);
