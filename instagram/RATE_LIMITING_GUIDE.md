# Instagram Rate Limiting Guide

## Recommended Delays

Instagram has strict rate limits. Use these delays to avoid getting blocked:

### Between Posts
- **Minimum**: 10 seconds
- **Recommended**: 10-15 seconds
- **Safe**: 15-20 seconds (if still getting blocked)

### Between Profiles
- **Minimum**: 30 seconds
- **Recommended**: 30-60 seconds
- **Safe**: 60+ seconds (for multiple profiles)

### After Rate Limit Error
- **Wait**: 10-15 minutes before retrying
- **Better**: Wait 30 minutes to 1 hour

## Current Settings

In `instagram_scraper.py`:
```python
DELAY_BETWEEN_POSTS = 15  # Base 15 seconds between posts
DELAY_BETWEEN_POSTS_JITTER = 5  # Random jitter (0-5 seconds) - makes requests more human-like
DELAY_BETWEEN_PROFILES = 60  # 60 seconds between profiles
RATE_LIMIT_WAIT = 1800  # Wait 30 minutes if rate limited (increased from 10)
RATE_LIMIT_COOLDOWN = 3600  # Wait 1 hour before retrying after rate limit
MAX_RETRIES = 1  # Maximum retries (reduced to avoid long waits)
```

## Time Calculations

### Fetching Posts
- **20 posts** with 15-20 second delays = **~5-7 minutes** (recommended)
- **10 posts** with 15-20 second delays = **~3-4 minutes** (safe)
- **50 posts** with 15-20 second delays = **~13-17 minutes** (may trigger rate limits)

### Processing Profiles
- **10 profiles** with 30-second delay = **~5 minutes**
- **20 profiles** with 30-second delay = **~10 minutes**

## Best Practices

1. **Start Small**: Fetch 10-20 posts first to test (current default: 20 posts)
2. **Increase Gradually**: If successful, increase to 30, then 40, then 50 posts
3. **Use Existing Data**: If you have JSON file, set `FETCH_POSTS_FIRST = False`
4. **Wait Between Runs**: Wait at least 1 hour between full runs (increased from 10 minutes)
5. **Partial Progress**: The script now saves partial progress when rate-limited - you can use it!
6. **Random Delays**: Jitter makes requests look more human-like and reduces detection

## If Still Getting Blocked

1. **Increase delays further**:
   ```python
   DELAY_BETWEEN_POSTS = 20  # 20 seconds
   DELAY_BETWEEN_POSTS_JITTER = 10  # 0-10 seconds jitter
   ```

2. **Reduce posts**:
   ```python
   FETCH_POSTS_COUNT = 10  # Only 10 posts per run
   ```

3. **Wait longer**: Wait 2-4 hours before trying again (Instagram's cooldown period)

4. **Use existing file**: Set `FETCH_POSTS_FIRST = False` and use your JSON file

5. **Use partial data**: The script saves partial progress - use it instead of refetching

6. **Check session**: Make sure your Instagram session file is valid and not expired

