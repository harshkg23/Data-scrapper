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
DELAY_BETWEEN_POSTS = 10  # 10 seconds between posts
DELAY_BETWEEN_PROFILES = 30  # 30 seconds between profiles
```

## Time Calculations

### Fetching Posts
- **50 posts** with 10-second delay = **~8-10 minutes**
- **20 posts** with 10-second delay = **~3-4 minutes**
- **10 posts** with 10-second delay = **~2 minutes**

### Processing Profiles
- **10 profiles** with 30-second delay = **~5 minutes**
- **20 profiles** with 30-second delay = **~10 minutes**

## Best Practices

1. **Start Small**: Fetch 10-20 posts first to test
2. **Increase Gradually**: If successful, increase to 50 posts
3. **Use Existing Data**: If you have JSON file, set `FETCH_POSTS_FIRST = False`
4. **Wait Between Runs**: Wait at least 1 hour between full runs
5. **Reduce Batch Size**: Fetch fewer posts at once

## If Still Getting Blocked

1. **Increase delays**:
   ```python
   DELAY_BETWEEN_POSTS = 15  # 15 seconds
   DELAY_BETWEEN_PROFILES = 60  # 1 minute
   ```

2. **Reduce posts**:
   ```python
   FETCH_POSTS_COUNT = 20  # Only 20 posts
   ```

3. **Wait longer**: Wait 1-2 hours before trying again

4. **Use existing file**: Set `FETCH_POSTS_FIRST = False` and use your JSON file

