# Batch Module

The current batch will be stoed in RAM until either a new bacth is created or a predefined memory size is reached for the batch
At which point it will be saved to flash in the upload contract format, with the file name being the batch ID
- Saving in contract format makes it super easy to send to server
- File name as batch ID will allow easy detection of the batch order without using extra memory
- Readings in mem will be saved in an array to avoid memory fragmentation, stored as raw bytes, arrays will preallocate as well to avoid reallocation


Will either need to reserve the flash up front for the batches or monitor available flash and start overwriting once the threshold is reached
Once the data it sent to the server it will be deleted from the device


Methods
- CreateNewBatch()
  - Gets current batch id from seq.bin (4 byte file for low overhead and reduce flash writes)
  - writes new file with name as {id}.json in contract format (may want to save in diff format to reduce size)
  - updates the current batch id in the gen cfg and saves it
  - If current batch has no data then do nothing
- AddPPGReading(bpm, rr_interval, quality_score, *timestamp)
  - if timestamp isnt provided then use current time
  - calc offset_ms based on timestamp and start timestamp for batch
  - Add to current batch in memory
- AddIMUReading(mvmt_level, mvmt_cnt, quality_score, *timestamp)
  - if timestamp isnt provided then use current time
  - calc offset_ms based on timestamp and start timestamp for batch
  - Add to current batch in memory
- GetEarliest()
  - Returns filename of earliest saved batch
  - Scans batch directory for smallest id
  - If no bacthes then returns None
- RmEarliest()
  - Deletes earliest batch from filesystem
