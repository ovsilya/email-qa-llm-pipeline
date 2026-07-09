# Batch Processing Guide for 40k Email Dataset

## Overview

The email QA system now supports batch processing for large datasets (40k+ emails). This guide explains how to use the new features for processing the emails_50k dataset.

## New Features

### 1. **Batch Processing Mode**
- Processes emails organized by S3 batch folders (e.g., `Batch_39`, `Batch_6`)
- Saves results incrementally (one CSV per batch)
- Prevents data loss if the process is interrupted

### 2. **Resume Capability**
- Tracks progress in `reports_results/progress.json`
- Automatically skips already processed batches/emails
- Can resume from the last checkpoint after interruption

### 3. **Verification Mode**
- Tests S3 access and batch structure before starting
- Verifies sample emails can be fetched
- Recommended before starting a 5-7 day run

## Usage

### Step 1: Verification (REQUIRED before long run)

```bash
python email_qa_system.py \
  --verify \
  --bucket email-qa-data \
  --prefix emails_50k/
```

This will:
- Check S3 access
- List all batch folders
- Verify sample emails can be fetched
- Report any issues before starting

**Expected output:**
```
✓ Verification passed: X emails checked across 3 batches
```

### Step 2: Start Batch Processing

```bash
python email_qa_system.py \
  --batch-mode \
  --resume \
  --bucket email-qa-data \
  --prefix emails_50k/ \
  --workers 1 \
  --prompt detection_prompt_v4.txt \
  --output-dir reports_results
```

**Key Parameters:**
- `--batch-mode`: Enables batch processing
- `--resume`: Enables resume capability (saves progress)
- `--workers 1`: Recommended to avoid rate limits (can use 2-3 if needed)
- `--output-dir`: Where batch CSVs and progress.json are saved

### Step 3: Monitor Progress

The script will:
- Process batches sequentially
- Save one CSV per batch: `genai_detection_results_Batch_XX.csv`
- Update `progress.json` after each batch
- Print progress: `[X/Y] Processing Batch_XX (N emails)`

**Progress file location:** `reports_results/progress.json`

Example progress file:
```json
{
  "completed_batches": ["Batch_1", "Batch_2", "Batch_3"],
  "completed_emails": ["Email_1.eml", "Email_2.eml", ...],
  "last_batch": "Batch_3",
  "last_update": "2025-11-23 18:00:00"
}
```

### Step 4: Resume After Interruption

If the script stops (timeout, error, manual stop), simply run the same command again:

```bash
python email_qa_system.py \
  --batch-mode \
  --resume \
  --bucket email-qa-data \
  --prefix emails_50k/ \
  --workers 1 \
  --prompt detection_prompt_v4.txt
```

The script will:
- Load `progress.json`
- Skip already completed batches
- Continue from the last batch
- Process only remaining emails

## Output Files

### Batch Results
- `reports_results/genai_detection_results_Batch_1.csv`
- `reports_results/genai_detection_results_Batch_2.csv`
- ... (one per batch)

### Combined Results
- `reports_results/genai_detection_results_combined.csv` (all batches combined)

### Progress Tracking
- `reports_results/progress.json` (updated after each batch)

## Recommendations Before Starting

### 1. **Test with Small Batch First**
```bash
# Process just one batch to verify everything works
python email_qa_system.py \
  --batch-mode \
  --bucket email-qa-data \
  --prefix emails_50k/Batch_1/ \
  --workers 1 \
  --prompt detection_prompt_v4.txt
```

### 2. **Monitor AWS Bedrock Quotas**
- Check your account's rate limits (ITPM, RPM, OTPM)
- Current settings: 1 worker, 1 second delay between calls
- If you have provisioned throughput, you can increase workers

### 3. **SageMaker Notebook Settings**
- **No timeout**: SageMaker notebooks can run indefinitely
- **Auto-save**: Enable auto-save for the notebook
- **Checkpoint**: The script saves progress after each batch, so interruptions are safe

### 4. **Cost Estimation**
- ~40k emails × ~$0.003 per email = ~$120 (approximate)
- Monitor AWS costs in CloudWatch
- Consider using provisioned throughput for better rate limits

### 5. **Backup Strategy**
- Progress file (`progress.json`) is critical - don't delete it
- Batch CSV files are saved incrementally - safe to delete after combining
- Combined CSV is the final output

### 6. **Error Handling**
- Rate limit errors: Script will retry automatically (up to 5 times)
- API errors: Will be logged, batch will continue
- If a batch fails completely, you can manually remove it from `progress.json` to retry

### 7. **Performance Tips**
- **1 worker**: Safest, avoids rate limits (~10-15 emails/minute)
- **2-3 workers**: Faster but may hit rate limits (~20-30 emails/minute)
- **Expected time**: 40k emails with 1 worker ≈ 3-5 days

### 8. **Monitoring Commands**

Check progress:
```bash
# View progress file
cat reports_results/progress.json

# Count completed batches
ls reports_results/genai_detection_results_Batch_*.csv | wc -l

# Check combined results
wc -l reports_results/genai_detection_results_combined.csv
```

## Troubleshooting

### Issue: "No batches found"
- Check S3 prefix: Should be `emails_50k/` (with trailing slash)
- Verify batch folder structure: `emails_50k/Batch_XX/Email_*.eml`

### Issue: "Verification failed"
- Check AWS credentials
- Verify S3 bucket access
- Check bucket name and prefix

### Issue: "Rate limit errors"
- Reduce `--workers` to 1
- Script will retry automatically
- Consider using provisioned throughput

### Issue: "Progress not resuming"
- Check `progress.json` exists and is valid JSON
- Verify file permissions
- Check that `--resume` flag is set

## Example Workflow

```bash
# 1. Verify access
python email_qa_system.py --verify --bucket email-qa-data --prefix emails_50k/

# 2. Test with one batch
python email_qa_system.py --batch-mode --bucket email-qa-data --prefix emails_50k/Batch_1/ --workers 1

# 3. Start full processing
nohup python email_qa_system.py \
  --batch-mode \
  --resume \
  --bucket email-qa-data \
  --prefix emails_50k/ \
  --workers 1 \
  --prompt detection_prompt_v4.txt \
  > processing.log 2>&1 &

# 4. Monitor progress
tail -f processing.log
cat reports_results/progress.json
```

## Summary

✅ **Verification**: Always run `--verify` first  
✅ **Batch Mode**: Use `--batch-mode` for large datasets  
✅ **Resume**: Always use `--resume` for long runs  
✅ **Workers**: Start with 1, increase if no rate limits  
✅ **Monitoring**: Check `progress.json` and batch CSVs regularly  
✅ **Backup**: Don't delete `progress.json` until processing is complete

