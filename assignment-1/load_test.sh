#!/bin/bash
# load_test.sh
# Simple script to stress test the transcoding service

set -e

# 1. Get token
TOKEN=$(curl -s -X POST http://localhost:3000/login \
  -H "Content-Type: application/json" \
  -d '{"username":"CAB432","password":"supersecret"}' | jq -r .authToken)

# 2. Upload test file once
FILE_ID=$(curl -s -X POST "http://localhost:3000/files" \
  -H "Authorization: Bearer $TOKEN" \
  -F "uploaded=@sample_input.mp4" | jq -r .file_id)

echo "Uploaded sample_input.mp4 with file_id=$FILE_ID"

# 3. Launch multiple jobs in parallel
NUM_JOBS=10
for i in $(seq 1 $NUM_JOBS); do
  curl -s -X POST "http://localhost:3000/jobs?file_id=$FILE_ID" \
    -H "Authorization: Bearer $TOKEN" > /dev/null &
done

echo "Launched $NUM_JOBS jobs. Open another terminal and run: htop"
wait

