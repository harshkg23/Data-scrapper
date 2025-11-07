"""
Instagram Scraper for Mutual Fund Related Posts - Commenter Profile Extractor
Scrapes Instagram posts from a profile, filters posts based on mutual fund keywords,
and extracts user profiles who commented on those posts.

WORKFLOW:
1. Fetch posts from Instagram profile (e.g., @mutualfundswithgroww)
2. Filter posts that contain mutual fund keywords
3. Extract commenter profiles from filtered posts
4. Save commenter profiles with post context to filtered_posts.json

IMPORTANT NOTES:
- Instagram REQUIRES authentication (login) to access comments
- Rate limiting is handled with delays and jitter to avoid blocks
- Comments may be rate-limited - script saves partial progress
- Use session file authentication for best results
"""

import instaloader
import re
import json
from typing import List, Dict, Set, Optional
from datetime import datetime
import sys
import getpass
import os
import time
import random


# ==================== CONFIGURATION ====================

# Keywords to search for in post captions
MUTUAL_FUND_KEYWORDS = [
    "mutual fund",
    "mutual funds",
    "sip",
    "systematic investment plan",
    "nav",
    "net asset value",
    "portfolio",
    "portfolio construction",
    "investment",
    "investing",
    "equity fund",
    "debt fund",
    "index fund",
    "elss",
    "tax saving",
    "tax saving fund",
    "large cap",
    "mid cap",
    "small cap",
    "hybrid fund",
    "liquid fund",
    "balanced fund"
]

# ===== SEARCH MODE =====
# ⚠️ IMPORTANT: Instagram BLOCKS hashtag API access even with login (403 errors)
# Hashtag discovery does NOT work - Instagram actively prevents it

# API_JSON_MODE: Process Instagram API JSON response
#   - Loads API JSON response (saves if not exists)
#   - Extracts post codes from first N posts
#   - Fetches profiles using instaloader
#   - Works with large JSON files!

API_JSON_MODE = True  # Process API JSON response
API_JSON_FILE = "api_response.json"  # Path to your API JSON file
API_MAX_POSTS = None  # Process first N posts (None = process all posts in file)

# Fetch posts configuration
FETCH_POSTS_FIRST = True  # Fetch posts from Instagram before processing
FETCH_FROM_PROFILE = "mutualfundswithgroww"  # Profile to fetch posts from
FETCH_POSTS_COUNT = 50  # Number of posts to fetch
# NOTE: With 15-20 second delays, fetching 50 posts takes ~13-17 minutes
# Increase gradually if rate limits are not hit
# Use smaller batches to avoid getting blocked!

# Comment extraction configuration
EXTRACT_COMMENTER_PROFILES = True  # Extract commenter profiles instead of post authors
MAX_COMMENTS_PER_POST_TO_EXTRACT = 100  # Maximum comments to extract per post (None for all)

# PROFILE_EXPANSION_MODE: Discover mutual fund profiles automatically
#   - Starts with seed profiles (known mutual fund accounts)
#   - Scrapes their posts to find @mentions
#   - Discovers profiles that post about mutual funds
#   - Works without hashtag API!

PROFILE_EXPANSION_MODE = False  # Discover profiles from seed accounts
PROFILE_MODE = True  # Scrape discovered profiles
AUTO_DISCOVERY_MODE = False  # Hashtag discovery doesn't work

# Seed profiles to start with (known mutual fund related accounts)
# Add 2-5 known mutual fund companies/accounts here
# The script will discover related profiles from their posts
SEED_PROFILES = [
    "mutualfundswithgroww",  # Added seed profile
    # Add more known mutual fund companies, financial advisors, etc.
    # Example (replace with real usernames you find):
    # "hdfcmutualfund",
    # "sbi_mutual_fund",
    # "iciciprudentialmf",
    # "personalfinanceindia",
    # Find these by searching Instagram manually for #mutualfunds
]

# Maximum related profiles to discover per seed profile
MAX_RELATED_PROFILES = 20

# Rate limiting configuration (to avoid Instagram blocks)
# IMPORTANT: Instagram has strict rate limits. Increase these if getting blocked:
DELAY_BETWEEN_POSTS = 15  # Base seconds to wait between posts (recommended: 15-20 seconds)
DELAY_BETWEEN_POSTS_JITTER = 5  # Random jitter to add (makes requests more human-like)
DELAY_BETWEEN_PROFILES = 60  # Seconds to wait between profiles (recommended: 60+ seconds)
RATE_LIMIT_WAIT = 1800  # Wait 30 minutes if Instagram says "wait a few minutes" (increased from 10)
MAX_RETRIES = 1  # Maximum retries for rate limit errors (reduced to avoid long waits)
RATE_LIMIT_COOLDOWN = 3600  # Wait 1 hour before retrying after rate limit (seconds)

# Comment discovery configuration
MAX_COMMENTS_PER_POST = 50  # Maximum comments to check per post
USE_COMMENTS_FOR_DISCOVERY = True  # Extract profiles from comments (slower but finds more profiles)

# ===== MANUAL PROFILE MODE =====
# Add Instagram usernames here to scrape directly (without expansion)
PROFILES_TO_SCRAPE = [
    # Add usernames here if you want to scrape specific profiles
    # This works independently of seed profiles
]

# Number of posts to fetch per hashtag (set to None for all posts, or specify a number)
POSTS_PER_HASHTAG = 50

# Login configuration (REQUIRED for hashtag searching)
# Option 1: Set credentials here (not recommended for security)
INSTAGRAM_USERNAME = "test1a91"  # e.g., "your_username"
INSTAGRAM_PASSWORD = "muNzev-1godja-sabnaq"  # e.g., "your_password"

# Option 2: Set to True to prompt for credentials at runtime (recommended)
PROMPT_FOR_LOGIN = False  # Set to False if using session file

# Option 3: Use session file (BEST for avoiding checkpoint/password change issues)
# To create a session file:
#   1. Run: instaloader --login YOUR_USERNAME
#   2. Complete verification in browser (even if it asks to change password)
#   3. This creates: session-YOUR_USERNAME
#   4. Then set: SESSION_FILE = "YOUR_USERNAME"
#   5. Set: PROMPT_FOR_LOGIN = False (to skip password prompt)
#
# IMPORTANT: If Instagram asks to change password during session creation:
#   - You can change it (one-time thing)
#   - Or skip if possible
#   - After verification, session file will be saved
#   - Future runs won't need password change!
SESSION_FILE = "test1a91"  # e.g., "test1a91" (without "session-" prefix)

# Output file for results
OUTPUT_FILE = "filtered_posts.json"


# ==================== HELPER FUNCTIONS ====================

def remove_emojis(text: str) -> str:
    """
    Remove emojis and other non-ASCII characters from text.
    
    Args:
        text: Input text string
        
    Returns:
        Text with emojis removed
    """
    if not text:
        return ""
    
    # Remove emojis using regex
    emoji_pattern = re.compile(
        "["
        "\U0001F600-\U0001F64F"  # emoticons
        "\U0001F300-\U0001F5FF"  # symbols & pictographs
        "\U0001F680-\U0001F6FF"  # transport & map symbols
        "\U0001F1E0-\U0001F1FF"  # flags (iOS)
        "\U00002702-\U000027B0"
        "\U000024C2-\U0001F251"
        "]+", flags=re.UNICODE
    )
    return emoji_pattern.sub('', text)


def normalize_text(text: str) -> str:
    """
    Normalize text by removing emojis and converting to lowercase.
    
    Args:
        text: Input text string
        
    Returns:
        Normalized text (lowercase, no emojis)
    """
    if not text:
        return ""
    text = remove_emojis(text)
    return text.lower().strip()


def contains_keyword(text: str, keywords: List[str]) -> bool:
    """
    Check if the normalized text contains any of the specified keywords.
    
    Args:
        text: Text to search in
        keywords: List of keywords to search for
        
    Returns:
        True if any keyword is found, False otherwise
    """
    normalized_text = normalize_text(text)
    
    for keyword in keywords:
        # Use word boundaries to match whole words
        pattern = r'\b' + re.escape(keyword.lower()) + r'\b'
        if re.search(pattern, normalized_text):
            return True
    
    return False


def extract_post_data(post) -> Dict:
    """
    Extract relevant data from an Instagram post.
    
    Args:
        post: Instaloader Post object
        
    Returns:
        Dictionary containing post data
    """
    caption = post.caption if post.caption else ""
    
    return {
        "post_id": post.shortcode,
        "url": f"https://www.instagram.com/p/{post.shortcode}/",
        "username": post.owner_username,
        "caption": caption,
        "caption_normalized": normalize_text(caption),
        "likes": post.likes,
        "comments": post.comments,
        "timestamp": post.date_utc.isoformat() if post.date_utc else None,
        "is_video": post.is_video,
        "hashtags": post.caption_hashtags if post.caption_hashtags else [],
        "mentions": post.caption_mentions if post.caption_mentions else []
    }


def load_session(loader: instaloader.Instaloader, session_file: Optional[str] = None) -> bool:
    """
    Load Instagram session from a session file.
    This avoids checkpoint issues.
    
    Args:
        loader: Instaloader instance
        session_file: Username (session file will be session-{username})
        
    Returns:
        True if session loaded successfully, False otherwise
    """
    if not session_file:
        return False
    
    try:
        print(f"\n🔐 Loading session from: session-{session_file}")
        # Instaloader saves session files in AppData\Local\Instaloader\ by default
        # We can just pass the username and it will find it automatically
        loader.load_session_from_file(session_file)
        
        # Verify login
        if loader.context.is_logged_in:
            username = loader.context.username
            print(f"✅ Successfully loaded session for @{username}!")
            return True
        else:
            print("⚠️  Session file exists but user is not logged in")
            return False
    except FileNotFoundError:
        print(f"❌ Session file 'session-{session_file}' not found!")
        print(f"   Default location: C:\\Users\\{os.environ.get('USERNAME', 'USER')}\\AppData\\Local\\Instaloader\\session-{session_file}")
        print(f"   Create it by running: python -m instaloader --login {session_file}")
        return False
    except Exception as e:
        print(f"⚠️  Error loading session: {str(e)}")
        return False


# ==================== LOGIN FUNCTION ====================

def login_to_instagram(loader: instaloader.Instaloader, 
                       username: Optional[str] = None, 
                       password: Optional[str] = None,
                       prompt: bool = True) -> bool:
    """
    Login to Instagram using provided credentials or prompt for them.
    
    Args:
        loader: Instaloader instance
        username: Instagram username (optional)
        password: Instagram password (optional)
        prompt: Whether to prompt for credentials if not provided
        
    Returns:
        True if login successful, False otherwise
    """
    # Check if already logged in
    try:
        if loader.context.is_logged_in:
            print("✅ Already logged in to Instagram")
            return True
    except:
        pass
    
    # Get credentials
    if not username and prompt:
        print("\n🔐 Instagram Login Required")
        print("=" * 60)
        print("To search ALL of Instagram via hashtags, login is required.")
        print("Enter your Instagram credentials (password will be hidden):")
        username = input("Username: ").strip()
        password = getpass.getpass("Password: ")
        print("=" * 60)
    elif not username:
        print("⚠️  No credentials provided. Attempting without login...")
        return False
    
    if not username or not password:
        print("⚠️  Missing credentials. Attempting without login...")
        return False
    
    # Attempt login
    try:
        print(f"\n🔐 Logging in as @{username}...")
        loader.login(username, password)
        print("✅ Successfully logged in to Instagram!")
        return True
    except instaloader.exceptions.BadCredentialsException:
        print("❌ Error: Invalid username or password")
        return False
    except instaloader.exceptions.TwoFactorAuthRequiredException:
        print("❌ Error: Two-factor authentication is required")
        print("   Tip: You may need to use a session file instead.")
        return False
    except instaloader.exceptions.ConnectionException as e:
        error_msg = str(e)
        if "Checkpoint" in error_msg or "checkpoint" in error_msg:
            print("❌ Error: Instagram requires security verification (Checkpoint)")
            print("\n" + "="*60)
            print("🔒 SECURITY VERIFICATION REQUIRED")
            print("="*60)
            print("Instagram detected automated login and requires verification.")
            
            # Extract URL from error message
            import re
            url_match = re.search(r'(/auth_platform/[^\s]+)', error_msg)
            if url_match:
                checkpoint_url = url_match.group(1)
                full_url = f"https://www.instagram.com{checkpoint_url}"
                print(f"\n📍 VERIFICATION URL:")
                print(f"   {full_url}")
                print("\nTo resolve this:")
                print("1. Copy the URL above")
                print("2. Open it in your web browser")
                print("3. Complete the verification (captcha/email/SMS)")
                print("4. After verification, try running the script again")
            else:
                print("\nTo resolve this:")
                print("1. Check the full error message above for a URL")
                print("2. Open it in your web browser")
                print("3. Complete the verification (captcha/email/SMS)")
                print("4. After verification, try running the script again")
            
            print("\n" + "-"*60)
            print("💡 RECOMMENDED: Use Session File Method")
            print("-"*60)
            print("This avoids checkpoint issues:")
            print("1. Run: instaloader --login YOUR_USERNAME")
            print("2. Complete verification in browser")
            print("3. Set SESSION_FILE = 'YOUR_USERNAME' in the script")
            print("="*60)
            return False
        print(f"❌ Connection error during login: {str(e)}")
        return False
    except Exception as e:
        error_msg = str(e)
        print(f"\n📋 Full error message: {error_msg}")  # Always show full error
        
        if "Checkpoint" in error_msg or "checkpoint" in error_msg:
            print("\n" + "="*60)
            print("🔒 SECURITY VERIFICATION REQUIRED")
            print("="*60)
            print("Instagram detected automated login and requires verification.")
            
            # Extract URL from error message - try multiple patterns
            import re
            checkpoint_url = None
            
            # Pattern 1: /auth_platform/?apc=...
            url_match = re.search(r'(/auth_platform/[^\s\)]+)', error_msg)
            if url_match:
                checkpoint_url = url_match.group(1).rstrip(' -')
            
            # Pattern 2: https://...
            if not checkpoint_url:
                url_match2 = re.search(r'(https?://[^\s\)]+)', error_msg)
                if url_match2:
                    checkpoint_url = url_match2.group(1).rstrip(' -')
            
            if checkpoint_url:
                # Make sure it's a full URL
                if checkpoint_url.startswith('/'):
                    full_url = f"https://www.instagram.com{checkpoint_url}"
                else:
                    full_url = checkpoint_url
                
                print(f"\n📍 VERIFICATION URL FOUND:")
                print(f"   {full_url}")
                print("\n📝 Steps to resolve:")
                print("1. Copy the URL above")
                print("2. Open it in your web browser")
                print("3. Complete the verification (captcha/email/SMS)")
                print("4. After verification, try running the script again")
            else:
                print("\n⚠️  Could not extract URL automatically.")
                print("Look in the error message above for a URL starting with:")
                print("   /auth_platform/  or  https://")
                print("Copy that URL and open it in your browser")
            
            print("\n" + "-"*60)
            print("💡 RECOMMENDED: Use Session File Method")
            print("-"*60)
            print("This avoids checkpoint issues:")
            print("1. Run: instaloader --login test1a91")
            print("2. Complete verification in browser (it will show the URL)")
            print("3. Set SESSION_FILE = 'test1a91' in the script")
            print("4. Run the script again")
            print("="*60)
            return False
        print(f"❌ Login error: {str(e)}")
        return False


# ==================== DISCOVER PROFILES FROM HASHTAGS ====================

def discover_profiles_from_hashtags(loader: instaloader.Instaloader, hashtags: List[str], 
                                    max_profiles_per_hashtag: int = 20) -> Set[str]:
    """
    Discover Instagram profiles by searching hashtags.
    Extracts usernames from posts found in hashtags.
    
    Args:
        loader: Instaloader instance (should be logged in)
        hashtags: List of hashtag names to search
        max_profiles_per_hashtag: Maximum profiles to discover per hashtag
        
    Returns:
        Set of discovered usernames
    """
    discovered_profiles = set()
    
    print("=" * 60)
    print("🔍 DISCOVERING PROFILES FROM HASHTAGS")
    print("=" * 60)
    print("Searching hashtags to find accounts that post about mutual funds...")
    print("=" * 60)
    
    for hashtag_name in hashtags:
        if not hashtag_name or not hashtag_name.strip():
            continue
            
        hashtag_name = hashtag_name.strip().replace('#', '')
        profiles_found = 0
        
        try:
            print(f"\n🔍 Searching hashtag: #{hashtag_name}")
            hashtag = instaloader.Hashtag.from_name(loader.context, hashtag_name)
            
            post_count = 0
            for post in hashtag.get_posts():
                if profiles_found >= max_profiles_per_hashtag:
                    break
                
                post_count += 1
                try:
                    username = post.owner_username
                    if username and username not in discovered_profiles:
                        discovered_profiles.add(username)
                        profiles_found += 1
                        print(f"  ✓ Found profile #{profiles_found}: @{username}")
                    
                    # Limit posts checked per hashtag
                    if post_count >= max_profiles_per_hashtag * 3:  # Check 3x posts to find unique profiles
                        break
                        
                except Exception as e:
                    continue
            
            print(f"  ✅ Found {profiles_found} new profiles from #{hashtag_name}")
            
        except instaloader.exceptions.QueryReturnedBadRequestException:
            print(f"  ❌ Hashtag '#{hashtag_name}' not found or inaccessible")
        except instaloader.exceptions.LoginRequiredException:
            print(f"  ❌ Login required for hashtag '#{hashtag_name}'")
        except instaloader.exceptions.ConnectionException as e:
            error_str = str(e).lower()
            if "403" in error_str or "forbidden" in error_str:
                print(f"  ⚠️  Access blocked for #{hashtag_name} (403) - trying next hashtag...")
            else:
                print(f"  ❌ Connection error: {str(e)}")
        except Exception as e:
            error_str = str(e).lower()
            if "403" in error_str or "forbidden" in error_str:
                print(f"  ⚠️  Access blocked for #{hashtag_name} (403) - trying next hashtag...")
            else:
                print(f"  ⚠️  Error searching #{hashtag_name}: {str(e)}")
    
    print("\n" + "=" * 60)
    print(f"📊 DISCOVERY SUMMARY")
    print("=" * 60)
    print(f"Total profiles discovered: {len(discovered_profiles)}")
    if discovered_profiles:
        print(f"Profiles: {', '.join(['@' + p for p in list(discovered_profiles)[:10]])}")
        if len(discovered_profiles) > 10:
            print(f"... and {len(discovered_profiles) - 10} more")
    print("=" * 60)
    
    return discovered_profiles


# ==================== DISCOVER PROFILES FROM SEED ACCOUNTS ====================

def discover_profiles_from_seeds(loader: instaloader.Instaloader, seed_profiles: List[str],
                                 keywords: List[str], max_related: int = 20,
                                 max_posts_per_seed: int = 30) -> Set[str]:
    """
    Discover mutual fund related profiles by analyzing seed accounts.
    
    Extracts profiles from:
    1. @mentions in post captions
    2. Commenters on mutual fund posts (people who comment are interested!)
    3. @mentions in comments
    
    This finds profiles even if posts don't have @mentions in captions!
    
    Args:
        loader: Instaloader instance
        seed_profiles: List of seed profile usernames
        keywords: Keywords to identify relevant profiles
        max_related: Maximum profiles to discover per seed
        max_posts_per_seed: Maximum posts to check per seed
        
    Returns:
        Set of discovered usernames
    """
    discovered_profiles = set()
    all_mentions = set()
    
    print("=" * 60)
    print("🔍 DISCOVERING MUTUAL FUND PROFILES")
    print("=" * 60)
    print("Analyzing seed profiles to find accounts interested in mutual funds...")
    print("=" * 60)
    
    for seed_username in seed_profiles:
        if not seed_username or not seed_username.strip():
            continue
            
        seed_username = seed_username.strip().replace('@', '')
        profiles_found = 0
        
        try:
            print(f"\n📊 Analyzing seed profile: @{seed_username}")
            profile = instaloader.Profile.from_username(loader.context, seed_username)
            
            print(f"  Profile: {profile.full_name or seed_username}")
            print(f"  Posts: {profile.mediacount}, Followers: {profile.followers}")
            
            post_count = 0
            retry_count = 0
            
            for post in profile.get_posts():
                if post_count >= max_posts_per_seed:
                    break
                
                # Add delay between posts to avoid rate limiting (with jitter)
                if post_count > 0:
                    delay = get_delay_with_jitter(DELAY_BETWEEN_POSTS, DELAY_BETWEEN_POSTS_JITTER)
                    time.sleep(delay)
                
                post_count += 1
                
                try:
                    # Extract mentions from post caption
                    caption = post.caption or ""
                    mentions = post.caption_mentions if post.caption_mentions else []
                    
                    # Check if post is about mutual funds
                    is_relevant = contains_keyword(caption, keywords)
                    
                    # Add mentioned profiles from caption
                    for mention in mentions:
                        if mention and mention not in discovered_profiles:
                            if is_relevant:
                                # Post is about mutual funds - add mentioned profile
                                discovered_profiles.add(mention)
                                profiles_found += 1
                                print(f"  ✓ Found mutual fund profile #{profiles_found}: @{mention} (from caption)")
                                if profiles_found >= max_related:
                                    break
                            else:
                                # Collect all mentions for potential expansion
                                all_mentions.add(mention)
                    
                    # Extract profiles from COMMENTS (if post is about mutual funds)
                    if is_relevant and USE_COMMENTS_FOR_DISCOVERY and profiles_found < max_related:
                        try:
                            comment_count = 0
                            for comment in post.get_comments():
                                if comment_count >= MAX_COMMENTS_PER_POST:
                                    break
                                
                                comment_count += 1
                                
                                # Get commenter username
                                commenter_username = comment.owner.username if comment.owner else None
                                
                                if commenter_username and commenter_username not in discovered_profiles:
                                    # Check if comment is also about mutual funds
                                    comment_text = comment.text or ""
                                    comment_is_relevant = contains_keyword(comment_text, keywords)
                                    
                                    # Add commenter if:
                                    # 1. Comment contains mutual fund keywords (highly relevant)
                                    # 2. OR post is about mutual funds (commenter is interested)
                                    if comment_is_relevant:
                                        discovered_profiles.add(commenter_username)
                                        profiles_found += 1
                                        print(f"  ✓ Found mutual fund profile #{profiles_found}: @{commenter_username} (commented about mutual funds)")
                                        
                                        if profiles_found >= max_related:
                                            break
                                    elif is_relevant:
                                        # Post is about mutual funds, commenter is likely interested
                                        discovered_profiles.add(commenter_username)
                                        profiles_found += 1
                                        print(f"  ✓ Found mutual fund profile #{profiles_found}: @{commenter_username} (commented on mutual fund post)")
                                        
                                        if profiles_found >= max_related:
                                            break
                                
                                # Also check for mentions in comments
                                if comment.text:
                                    comment_mentions = re.findall(r'@(\w+)', comment.text)
                                    for mention in comment_mentions:
                                        if mention and mention not in discovered_profiles:
                                            discovered_profiles.add(mention)
                                            profiles_found += 1
                                            print(f"  ✓ Found mutual fund profile #{profiles_found}: @{mention} (mentioned in comment)")
                                            if profiles_found >= max_related:
                                                break
                                
                                if profiles_found >= max_related:
                                    break
                            
                            if comment_count > 0:
                                print(f"    Checked {comment_count} comments on this post")
                                
                        except Exception as comment_error:
                            # Comments might not be accessible (private/rate limited)
                            # Just continue - this is not critical
                            pass
                    
                    if profiles_found >= max_related:
                        break
                    
                    retry_count = 0  # Reset retry count on success
                        
                except Exception as e:
                    error_str = str(e).lower()
                    
                    # Check for rate limiting
                    if "401" in error_str or "unauthorized" in error_str or "wait a few minutes" in error_str:
                        retry_count += 1
                        if retry_count <= MAX_RETRIES:
                            wait_time = RATE_LIMIT_WAIT * retry_count  # Exponential backoff
                            print(f"  ⚠️  Rate limited! Waiting {wait_time // 60} minutes before retry {retry_count}/{MAX_RETRIES}...")
                            time.sleep(wait_time)
                            continue  # Retry this post
                        else:
                            print(f"  ❌ Rate limit exceeded. Skipping remaining posts from @{seed_username}")
                            print(f"     Instagram is blocking requests. Please wait {RATE_LIMIT_WAIT // 60} minutes and try again.")
                            break
                    else:
                        # Other errors - just skip this post
                        continue
            
            print(f"  ✅ Found {profiles_found} mutual fund profiles from @{seed_username}")
            
            # If we didn't find enough keyword-matched profiles, add some from all mentions
            if profiles_found < max_related and all_mentions:
                remaining = max_related - profiles_found
                for mention in list(all_mentions)[:remaining]:
                    if mention not in discovered_profiles:
                        discovered_profiles.add(mention)
                        profiles_found += 1
                        print(f"  ✓ Added profile #{profiles_found}: @{mention}")
            
        except instaloader.exceptions.ProfileNotExistsException:
            print(f"  ❌ Profile '@{seed_username}' does not exist")
        except instaloader.exceptions.PrivateProfileNotFollowedException:
            print(f"  ❌ Profile '@{seed_username}' is private")
        except Exception as e:
            error_str = str(e).lower()
            if "401" in error_str or "unauthorized" in error_str or "wait a few minutes" in error_str:
                print(f"  ⚠️  Rate limited! Instagram is blocking requests.")
                print(f"     Please wait {RATE_LIMIT_WAIT // 60} minutes and try again.")
                print(f"     Or increase DELAY_BETWEEN_POSTS in the script (currently {DELAY_BETWEEN_POSTS}s)")
            else:
                print(f"  ⚠️  Error analyzing @{seed_username}: {str(e)}")
        
        # Add delay between profiles
        if seed_username != seed_profiles[-1]:  # Don't delay after last profile
            time.sleep(DELAY_BETWEEN_PROFILES)
    
    print("\n" + "=" * 60)
    print(f"📊 DISCOVERY SUMMARY")
    print("=" * 60)
    print(f"Total mutual fund profiles discovered: {len(discovered_profiles)}")
    if discovered_profiles:
        print(f"Profiles: {', '.join(['@' + p for p in list(discovered_profiles)[:10]])}")
        if len(discovered_profiles) > 10:
            print(f"... and {len(discovered_profiles) - 10} more")
    print("=" * 60)
    
    return discovered_profiles


# ==================== PROFILE SCRAPING FUNCTION ====================

def scrape_profile_posts(loader: instaloader.Instaloader, username: str, 
                        keywords: List[str], max_posts: int = None) -> List[Dict]:
    """
    Scrape posts from a specific Instagram profile and filter by keywords.
    
    Args:
        loader: Instaloader instance
        username: Instagram username (without @)
        keywords: List of keywords to filter posts
        max_posts: Maximum number of posts to fetch (None for all)
        
    Returns:
        List of filtered post dictionaries
    """
    filtered_posts = []
    
    try:
        print(f"\n📊 Scraping profile: @{username}")
        profile = instaloader.Profile.from_username(loader.context, username)
        
        print(f"  Profile: {profile.full_name or username}")
        print(f"  Posts available: {profile.mediacount}")
        print(f"  Followers: {profile.followers}")
        
        post_count = 0
        matched_count = 0
        retry_count = 0
        
        for post in profile.get_posts():
            if max_posts and post_count >= max_posts:
                break
            
            # Add delay between posts to avoid rate limiting
            if post_count > 0:
                time.sleep(DELAY_BETWEEN_POSTS)
            
            post_count += 1
            
            try:
                # Extract post data
                post_data = extract_post_data(post)
                
                # Check if post matches any keyword
                if contains_keyword(post_data["caption"], keywords):
                    matched_count += 1
                    post_data["source_profile"] = username
                    filtered_posts.append(post_data)
                    print(f"  ✓ Match {matched_count}: {post_data['url']}")
                
                # Progress indicator
                if post_count % 10 == 0:
                    print(f"  Processed {post_count} posts, found {matched_count} matches...")
                
                retry_count = 0  # Reset retry count on success
            
            except Exception as e:
                error_str = str(e).lower()
                
                # Check for rate limiting
                if "401" in error_str or "unauthorized" in error_str or "wait a few minutes" in error_str:
                    retry_count += 1
                    if retry_count <= MAX_RETRIES:
                        wait_time = RATE_LIMIT_WAIT * retry_count
                        print(f"  ⚠️  Rate limited! Waiting {wait_time // 60} minutes before retry {retry_count}/{MAX_RETRIES}...")
                        time.sleep(wait_time)
                        continue  # Retry this post
                    else:
                        print(f"  ❌ Rate limit exceeded. Skipping remaining posts from @{username}")
                        break
                else:
                    print(f"  ⚠️  Error processing post {post_count}: {str(e)}")
                    continue
        
        print(f"  ✅ Completed: {post_count} posts processed, {matched_count} matches found")
        
    except instaloader.exceptions.ProfileNotExistsException:
        print(f"  ❌ Error: Profile '@{username}' does not exist")
    except instaloader.exceptions.PrivateProfileNotFollowedException:
        print(f"  ❌ Error: Profile '@{username}' is private and you're not following it")
    except instaloader.exceptions.LoginRequiredException:
        print(f"  ❌ Error: Login required to access profile '@{username}'")
    except instaloader.exceptions.ConnectionException as e:
        error_str = str(e).lower()
        if "403" in error_str or "forbidden" in error_str:
            print(f"  ❌ Error: 403 Forbidden - Access denied for profile '@{username}'")
            print(f"     Try logging in or check if the profile exists")
        else:
            print(f"  ❌ Connection error: {str(e)}")
    except Exception as e:
        error_str = str(e).lower()
        if "403" in error_str or "forbidden" in error_str:
            print(f"  ❌ Error: 403 Forbidden - Access denied for profile '@{username}'")
        else:
            print(f"  ❌ Error scraping profile '@{username}': {str(e)}")
            print(f"     Exception type: {type(e).__name__}")
    
    return filtered_posts


# ==================== HASHTAG SCRAPING FUNCTION (Legacy - may not work) ====================

def scrape_hashtag_posts(loader: instaloader.Instaloader, hashtag_name: str, 
                        keywords: List[str], max_posts: int = None) -> List[Dict]:
    """
    Scrape posts from a specific hashtag and filter by keywords.
    This searches ALL of Instagram for posts with this hashtag!
    
    Args:
        loader: Instaloader instance
        hashtag_name: Name of the hashtag to scrape (without #)
        keywords: List of keywords to filter posts
        max_posts: Maximum number of posts to fetch (None for all)
        
    Returns:
        List of filtered post dictionaries
    """
    filtered_posts = []
    
    try:
        print(f"\n🔍 Searching ALL Instagram via hashtag: #{hashtag_name}")
        print(f"   This will find posts from ANY profile that uses this hashtag!")
        
        # Verify we're logged in before attempting
        if not loader.context.is_logged_in:
            print("  ⚠️  Not logged in - attempting hashtag access may fail")
        
        hashtag = instaloader.Hashtag.from_name(loader.context, hashtag_name)
        
        post_count = 0
        matched_count = 0
        
        for post in hashtag.get_posts():
            if max_posts and post_count >= max_posts:
                break
            
            post_count += 1
            
            try:
                # Extract post data
                post_data = extract_post_data(post)
                
                # Check if post matches any keyword
                if contains_keyword(post_data["caption"], keywords):
                    matched_count += 1
                    post_data["matched_hashtag"] = hashtag_name
                    filtered_posts.append(post_data)
                    print(f"  ✓ Match {matched_count}: @{post_data['username']} - {post_data['url']}")
                
                # Progress indicator
                if post_count % 10 == 0:
                    print(f"  Processed {post_count} posts, found {matched_count} matches...")
            
            except Exception as e:
                print(f"  ⚠️  Error processing post {post_count}: {str(e)}")
                continue
        
        print(f"  ✅ Completed: {post_count} posts processed, {matched_count} matches found")
        
    except instaloader.exceptions.QueryReturnedBadRequestException:
        print(f"  ❌ Error: Hashtag '#{hashtag_name}' not found or inaccessible")
    except instaloader.exceptions.LoginRequiredException:
        print(f"  ❌ Error: Login required for hashtag '#{hashtag_name}'")
        print(f"     Instagram requires authentication. Please log in first.")
    except instaloader.exceptions.ConnectionException as e:
        error_str = str(e).lower()
        if "403" in error_str or "forbidden" in error_str or "login_required" in error_str:
            print(f"  ❌ Error: 403 Forbidden - Login required for hashtag '#{hashtag_name}'")
            print(f"     Instagram requires login to search hashtags.")
            print(f"     Please log in to your Instagram account.")
        else:
            print(f"  ❌ Connection error: {str(e)}")
    except Exception as e:
        error_str = str(e).lower()
        if "403" in error_str or "forbidden" in error_str or "login_required" in error_str:
            print(f"  ❌ Error: 403 Forbidden - Access denied for hashtag '#{hashtag_name}'")
            print(f"     Instagram requires login to search hashtags.")
        else:
            print(f"  ❌ Error scraping hashtag '#{hashtag_name}': {str(e)}")
            print(f"     Exception type: {type(e).__name__}")
    
    return filtered_posts


def scrape_with_profile_expansion(seed_profiles: List[str], keywords: List[str],
                                 max_related_per_seed: int = 20,
                                 max_posts_per_seed: int = 30,
                                 max_posts_per_profile: int = None) -> List[Dict]:
    """
    Discover mutual fund profiles from seed accounts, then scrape their posts.
    This works WITHOUT hashtag API - uses profile mentions instead!
    
    How it works:
    1. Starts with seed profiles (known mutual fund accounts)
    2. Scrapes their posts to find @mentions
    3. Discovers profiles that post about mutual funds
    4. Scrapes posts from all discovered profiles
    
    Args:
        seed_profiles: List of seed profile usernames to start with
        keywords: List of keywords to filter posts
        max_related_per_seed: Maximum profiles to discover per seed
        max_posts_per_seed: Maximum posts to check per seed
        max_posts_per_profile: Maximum posts to fetch per discovered profile
        
    Returns:
        List of all filtered post dictionaries
    """
    # Initialize Instaloader
    # Note: download_comments=True is needed to access comments for profile discovery
    loader = instaloader.Instaloader(
        download_pictures=False,
        download_videos=False,
        download_video_thumbnails=False,
        download_geotags=False,
        download_comments=USE_COMMENTS_FOR_DISCOVERY,  # Enable comments for discovery
        save_metadata=False,
        compress_json=False
    )
    
    # Attempt login (helps with private profiles, but not required for public ones)
    login_successful = False
    
    # Try session file first (avoids checkpoint issues)
    if SESSION_FILE:
        login_successful = load_session(loader, SESSION_FILE)
    
    # If session file didn't work, try username/password
    if not login_successful:
        if INSTAGRAM_USERNAME and INSTAGRAM_PASSWORD:
            print(f"\n🔐 Attempting login with username/password...")
            login_successful = login_to_instagram(loader, INSTAGRAM_USERNAME, INSTAGRAM_PASSWORD, prompt=False)
        elif PROMPT_FOR_LOGIN:
            login_successful = login_to_instagram(loader, prompt=True)
    
    # Final verification
    try:
        if loader.context.is_logged_in:
            username = loader.context.username
            print(f"✅ Logged in as @{username}")
            login_successful = True
        else:
            print("ℹ️  Not logged in (public profiles still work)")
            login_successful = False
    except Exception as e:
        print(f"⚠️  Could not verify login status: {str(e)}")
        login_successful = False
    
    # Step 1: Discover profiles from seed accounts (works without login for public profiles)
    discovered_profiles = discover_profiles_from_seeds(
        loader, seed_profiles, keywords, max_related_per_seed, max_posts_per_seed
    )
    
    if not discovered_profiles:
        print("\n⚠️  No profiles discovered from seed accounts.")
        print("   This may be due to:")
        print("   - Seed profiles don't mention other accounts")
        print("   - Posts don't contain mutual fund keywords")
        print("   - Profiles are private (login may help)")
        print("\n   You can manually add profiles to PROFILES_TO_SCRAPE list")
        discovered_profiles = set()
    
    # Step 2: Scrape posts from discovered profiles
    print("\n" + "=" * 60)
    print("📥 SCRAPING POSTS FROM DISCOVERED PROFILES")
    print("=" * 60)
    
    all_filtered_posts = []
    seen_post_ids = set()
    
    profiles_list = list(discovered_profiles)
    for idx, username in enumerate(profiles_list, 1):
        print(f"\n[{idx}/{len(profiles_list)}] Scraping @{username}...")
        filtered_posts = scrape_profile_posts(loader, username, keywords, max_posts_per_profile)
        
        # Add posts, avoiding duplicates
        for post in filtered_posts:
            if post["post_id"] not in seen_post_ids:
                seen_post_ids.add(post["post_id"])
                all_filtered_posts.append(post)
    
    return all_filtered_posts


def scrape_multiple_profiles(profiles: List[str], keywords: List[str], 
                             max_posts_per_profile: int = None) -> List[Dict]:
    """
    Scrape posts from multiple Instagram profiles and filter by keywords.
    
    Args:
        profiles: List of Instagram usernames (without @)
        keywords: List of keywords to filter posts
        max_posts_per_profile: Maximum posts to fetch per profile
        
    Returns:
        List of all filtered post dictionaries
    """
    # Initialize Instaloader
    # Note: download_comments=True is needed to access comments for profile discovery
    loader = instaloader.Instaloader(
        download_pictures=False,
        download_videos=False,
        download_video_thumbnails=False,
        download_geotags=False,
        download_comments=USE_COMMENTS_FOR_DISCOVERY,  # Enable comments for discovery
        save_metadata=False,
        compress_json=False
    )
    
    all_filtered_posts = []
    seen_post_ids = set()  # To avoid duplicates
    
    print("=" * 60)
    print("🚀 Starting Instagram Profile Scraper")
    print("=" * 60)
    print(f"📝 Keywords to search: {', '.join(keywords[:5])}...")
    print(f"👤 Profiles to scrape: {', '.join(['@' + p for p in profiles])}")
    print(f"📊 Max posts per profile: {max_posts_per_profile or 'All'}")
    print("=" * 60)
    
    for username in profiles:
        if not username or not username.strip():
            continue
            
        username = username.strip().replace('@', '')  # Remove @ if present
        filtered_posts = scrape_profile_posts(loader, username, keywords, max_posts_per_profile)
        
        # Add posts, avoiding duplicates
        for post in filtered_posts:
            if post["post_id"] not in seen_post_ids:
                seen_post_ids.add(post["post_id"])
                all_filtered_posts.append(post)
    
    return all_filtered_posts


def scrape_multiple_hashtags(hashtags: List[str], keywords: List[str], 
                             max_posts_per_hashtag: int = None) -> List[Dict]:
    """
    Scrape posts from multiple hashtags and filter by keywords.
    This searches ALL of Instagram - finds posts from ANY profile!
    
    Args:
        hashtags: List of hashtag names (without #)
        keywords: List of keywords to filter posts
        max_posts_per_hashtag: Maximum posts to fetch per hashtag
        
    Returns:
        List of all filtered post dictionaries
    """
    # Initialize Instaloader
    # Note: download_comments=True is needed to access comments for profile discovery
    loader = instaloader.Instaloader(
        download_pictures=False,
        download_videos=False,
        download_video_thumbnails=False,
        download_geotags=False,
        download_comments=USE_COMMENTS_FOR_DISCOVERY,  # Enable comments for discovery
        save_metadata=False,
        compress_json=False
    )
    
    # Attempt login (required for hashtag searching)
    login_successful = False
    if INSTAGRAM_USERNAME and INSTAGRAM_PASSWORD:
        login_successful = login_to_instagram(loader, INSTAGRAM_USERNAME, INSTAGRAM_PASSWORD, prompt=False)
    elif PROMPT_FOR_LOGIN:
        login_successful = login_to_instagram(loader, prompt=True)
    
    # Verify login status
    try:
        if loader.context.is_logged_in:
            print("✅ Verified: Successfully logged in to Instagram")
            login_successful = True
        else:
            print("⚠️  Warning: Login status unclear")
            login_successful = False
    except:
        pass
    
    if not login_successful:
        print("\n⚠️  Warning: Not logged in. Instagram requires login to search hashtags.")
        print("   The script will attempt to continue, but you may encounter 403 errors.")
        response = input("   Continue anyway? (y/n): ").strip().lower()
        if response != 'y':
            print("   Exiting...")
            return []
    
    # Double-check login before proceeding
    print("\n🔍 Verifying login status before searching...")
    try:
        # Try to access a simple endpoint to verify login
        test_profile = instaloader.Profile.from_username(loader.context, "instagram")
        print("✅ Login verified - ready to search hashtags!")
    except Exception as e:
        print(f"⚠️  Login verification failed: {str(e)}")
        print("   Instagram may still block hashtag access even with login.")
        response = input("   Continue anyway? (y/n): ").strip().lower()
        if response != 'y':
            return []
    
    all_filtered_posts = []
    seen_post_ids = set()  # To avoid duplicates
    
    print("\n" + "=" * 60)
    print("🌐 SEARCHING ALL OF INSTAGRAM")
    print("=" * 60)
    print("This will search hashtags to find posts from ANY profile on Instagram!")
    print("You don't need to add profiles manually - it discovers them automatically.")
    print("=" * 60)
    print(f"📝 Keywords to filter: {', '.join(keywords[:5])}...")
    print(f"🏷️  Hashtags to search: {', '.join(hashtags)}")
    print(f"📊 Max posts per hashtag: {max_posts_per_hashtag or 'All'}")
    print("=" * 60)
    
    for hashtag in hashtags:
        if not hashtag or not hashtag.strip():
            continue
        hashtag = hashtag.strip().replace('#', '')  # Remove # if present
        filtered_posts = scrape_hashtag_posts(loader, hashtag, keywords, max_posts_per_hashtag)
        
        # Add posts, avoiding duplicates
        for post in filtered_posts:
            if post["post_id"] not in seen_post_ids:
                seen_post_ids.add(post["post_id"])
                all_filtered_posts.append(post)
    
    return all_filtered_posts


def save_results(posts: List[Dict], output_file: str):
    """
    Save filtered posts to a JSON file.
    
    Args:
        posts: List of post dictionaries
        output_file: Path to output JSON file
    """
    output_data = {
        "scrape_timestamp": datetime.now().isoformat(),
        "total_posts": len(posts),
        "posts": posts
    }
    
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        print(f"\n💾 Results saved to: {output_file}")
    except Exception as e:
        print(f"\n❌ Error saving results: {str(e)}")


# ==================== API JSON PROCESSING ====================

def contains_keyword_api(text: str, keywords: List[str]) -> bool:
    """Check if text contains any mutual fund keyword."""
    if not text:
        return False
    normalized = normalize_text(text)
    for keyword in keywords:
        pattern = r'\b' + re.escape(keyword.lower()) + r'\b'
        if re.search(pattern, normalized):
            return True
    return False

def save_api_json_auto(api_file: str, api_data: dict) -> bool:
    """
    Automatically save API JSON data to file.
    
    Args:
        api_file: Path where to save the JSON file
        api_data: API response data dictionary
        
    Returns:
        True if saved successfully, False otherwise
    """
    try:
        with open(api_file, 'w', encoding='utf-8') as f:
            json.dump(api_data, f, indent=2, ensure_ascii=False)
        
        # Calculate file size
        json_str = json.dumps(api_data)
        file_size_mb = len(json_str.encode('utf-8')) / (1024 * 1024)
        
        print(f"✅ Saved API response to: {api_file}")
        print(f"📁 File size: {file_size_mb:.2f} MB")
        return True
    except Exception as e:
        print(f"❌ Error saving JSON file: {e}")
        return False

def get_delay_with_jitter(base_delay: int, jitter: int = 0) -> float:
    """
    Get delay time with random jitter to make requests more human-like.
    
    Args:
        base_delay: Base delay in seconds
        jitter: Maximum random jitter to add in seconds
        
    Returns:
        Delay time with jitter
    """
    if jitter > 0:
        return base_delay + random.uniform(0, jitter)
    return float(base_delay)


def save_partial_progress(api_file: str, edges: List[Dict], post_count: int):
    """
    Save partial progress when rate-limited.
    
    Args:
        api_file: Path to save the JSON file
        edges: List of post edges to save
        post_count: Number of posts fetched so far
    """
    if not edges:
        return
    
    try:
        api_response = {
            "data": {
                "xdt_api__v1__feed__user_timeline_graphql_connection": {
                    "edges": edges
                }
            },
            "_metadata": {
                "partial_fetch": True,
                "posts_fetched": post_count,
                "timestamp": datetime.now().isoformat(),
                "note": "Partial data saved due to rate limiting"
            }
        }
        
        with open(api_file, 'w', encoding='utf-8') as f:
            json.dump(api_response, f, indent=2, ensure_ascii=False)
        
        file_size_mb = os.path.getsize(api_file) / (1024 * 1024)
        print(f"  💾 Saved partial progress: {post_count} posts to {api_file}")
        print(f"  📁 File size: {file_size_mb:.2f} MB")
        print(f"  ⏰ You can continue fetching later or use this partial data")
    except Exception as e:
        print(f"  ⚠️  Could not save partial progress: {e}")


def fetch_posts_from_instagram(profile_name: str, max_posts: int = 50, api_file: str = None) -> Dict:
    """
    Fetch posts from Instagram profile and convert to API response format.
    Handles rate limiting with delays, jitter, and retries.
    Saves partial progress when rate-limited.
    
    Args:
        profile_name: Instagram username to fetch posts from
        max_posts: Maximum number of posts to fetch
        api_file: Path to save API response (optional, used for partial saves)
        
    Returns:
        Dictionary in API response format
    """
    print("=" * 60)
    print("📥 FETCHING POSTS FROM INSTAGRAM")
    print("=" * 60)
    print(f"📊 Fetching {max_posts} posts from @{profile_name}...")
    print(f"   Using {DELAY_BETWEEN_POSTS}-{DELAY_BETWEEN_POSTS + DELAY_BETWEEN_POSTS_JITTER}s delays with jitter")
    print("   (Random delays make requests look more human-like...)\n")
    
    # Initialize instaloader
    loader = instaloader.Instaloader(
        download_pictures=False,
        download_videos=False,
        download_comments=False,
        save_metadata=False
    )
    
    # Try to load session
    if SESSION_FILE:
        try:
            load_session(loader, SESSION_FILE)
            print(f"✅ Loaded session: {SESSION_FILE}")
        except:
            print("⚠️  Could not load session, continuing without login")
    
    try:
        profile = instaloader.Profile.from_username(loader.context, profile_name)
        print(f"  Profile: {profile.full_name or profile_name}")
        print(f"  Total posts available: {profile.mediacount}\n")
        
        edges = []
        post_count = 0
        retry_count = 0
        consecutive_errors = 0
        
        for post in profile.get_posts():
            if post_count >= max_posts:
                break
            
            # Add delay between posts with random jitter (except for first post)
            if post_count > 0:
                delay = get_delay_with_jitter(DELAY_BETWEEN_POSTS, DELAY_BETWEEN_POSTS_JITTER)
                time.sleep(delay)
            
            try:
                post_count += 1
                
                # Convert post to API response format
                post_node = {
                    "code": post.shortcode,
                    "pk": str(post.mediaid),
                    "id": f"{post.mediaid}_{post.owner_id}",
                    "ad_id": None,
                    "boosted_status": None,
                    "boost_unavailable_identifier": None,
                    "boost_unavailable_reason": None,
                    "caption": {
                        "has_translation": None,
                        "created_at": int(post.date_utc.timestamp()) if post.date_utc else None,
                        "pk": f"{post.mediaid}_caption",
                        "text": post.caption or ""
                    },
                    "caption_is_edited": False,
                    "feed_demotion_control": None,
                    "feed_recs_demotion_control": None,
                    "taken_at": int(post.date_utc.timestamp()) if post.date_utc else None,
                    "inventory_source": None,
                    "video_versions": None if not post.is_video else [],
                    "is_dash_eligible": None,
                    "number_of_qualities": None,
                    "video_dash_manifest": None,
                    "image_versions2": {
                        "candidates": [
                            {
                                "url": post.url
                            }
                        ]
                    } if post.url else None
                }
                
                edges.append({
                    "node": post_node
                })
                
                retry_count = 0  # Reset retry count on success
                consecutive_errors = 0  # Reset consecutive error count
                
                if post_count % 5 == 0:
                    print(f"  ✓ Fetched {post_count}/{max_posts} posts...")
                    
            except Exception as e:
                error_str = str(e).lower()
                consecutive_errors += 1
                
                # Check for rate limiting
                if "401" in error_str or "unauthorized" in error_str or "wait a few minutes" in error_str:
                    print(f"\n  ⚠️  Rate limited at post {post_count}!")
                    
                    # Save partial progress
                    if edges and api_file:
                        save_partial_progress(api_file, edges, post_count)
                    
                    # Don't retry immediately - Instagram needs time
                    print(f"  ⏸️  Instagram is blocking requests.")
                    print(f"  💡 Recommendations:")
                    print(f"     - Wait {RATE_LIMIT_COOLDOWN // 60} minutes before trying again")
                    print(f"     - Use the partial data saved in {api_file} if available")
                    print(f"     - Reduce FETCH_POSTS_COUNT to {max(10, max_posts // 2)} for next run")
                    break
                elif consecutive_errors >= 3:
                    # Too many consecutive errors - likely rate limited
                    print(f"\n  ⚠️  Multiple consecutive errors - possible rate limiting")
                    if edges and api_file:
                        save_partial_progress(api_file, edges, post_count)
                    break
                else:
                    # Other errors - just skip this post
                    if post_count <= 5:
                        print(f"  ⚠️  Error on post {post_count}: {str(e)[:50]}")
                    continue
        
        if post_count == 0:
            print("❌ Could not fetch any posts")
            return {}
        
        print(f"\n✅ Successfully fetched {post_count} posts")
        
        # Create API response format
        api_response = {
            "data": {
                "xdt_api__v1__feed__user_timeline_graphql_connection": {
                    "edges": edges
                }
            }
        }
        
        return api_response
        
    except instaloader.exceptions.ProfileNotExistsException:
        print(f"❌ Profile '@{profile_name}' does not exist")
        return {}
    except Exception as e:
        error_str = str(e).lower()
        if "401" in error_str or "unauthorized" in error_str or "wait a few minutes" in error_str:
            print(f"❌ Rate limited! Instagram is blocking requests.")
            print(f"   Please wait {RATE_LIMIT_COOLDOWN // 60} minutes before trying again")
            print(f"   Or use existing {API_JSON_FILE} file if you have one")
        else:
            print(f"❌ Error fetching posts: {e}")
        return {}

def extract_profiles_from_api_json(api_file: str, max_posts: int = None) -> List[Dict]:
    """
    Extract user profiles from Instagram API JSON response.
    Automatically saves JSON file if it doesn't exist.
    
    Args:
        api_file: Path to API JSON file
        max_posts: Maximum posts to process (None for all)
        
    Returns:
        List of profile dictionaries
    """
    print("=" * 60)
    print("🔍 PROCESSING API JSON RESPONSE")
    print("=" * 60)
    
    # Fetch posts first if enabled
    if FETCH_POSTS_FIRST and FETCH_FROM_PROFILE:
        print(f"\n📥 Step 1: Fetching posts from Instagram...")
        api_data = fetch_posts_from_instagram(FETCH_FROM_PROFILE, FETCH_POSTS_COUNT, api_file)
        
        if not api_data or not api_data.get("data"):
            print("\n⚠️  Failed to fetch posts from Instagram (rate limited)")
            
            # Fallback: Use existing JSON file if available
            if os.path.exists(api_file):
                print(f"   Using existing {api_file} file instead...")
                try:
                    with open(api_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    edges_count = len(data.get("data", {}).get("xdt_api__v1__feed__user_timeline_graphql_connection", {}).get("edges", []))
                    if edges_count > 0:
                        print(f"   ✅ Found {edges_count} posts in existing file")
                    else:
                        print(f"   ⚠️  Existing file is empty")
                        return []
                except Exception as e:
                    print(f"   ❌ Error reading existing file: {e}")
                    return []
            else:
                print("   No existing JSON file found. Please wait and try again later.")
                return []
        else:
            # Save fetched posts to JSON file
            print(f"\n💾 Step 2: Saving fetched posts to {api_file}...")
            with open(api_file, 'w', encoding='utf-8') as f:
                json.dump(api_data, f, indent=2, ensure_ascii=False)
            
            edges_count = len(api_data["data"]["xdt_api__v1__feed__user_timeline_graphql_connection"]["edges"])
            print(f"✅ Saved {edges_count} posts to {api_file}\n")
            
            # Use the fetched data directly
            data = api_data
    else:
        # Load JSON file (must exist - user provides it)
        if not os.path.exists(api_file):
            print(f"❌ File not found: {api_file}")
            print(f"\n📋 Instructions:")
            print(f"   Option 1: Set FETCH_POSTS_FIRST = True to fetch posts automatically")
            print(f"   Option 2: Save your Instagram API response JSON to: {api_file}")
            return []
        
        print(f"📂 Loading: {api_file}")
        
        try:
            with open(api_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Check if this is a partial file with metadata
            if "_metadata" in data and data["_metadata"].get("partial_fetch"):
                posts_fetched = data["_metadata"].get("posts_fetched", 0)
                timestamp = data["_metadata"].get("timestamp", "unknown")
                print(f"  ℹ️  Found partial data from previous run:")
                print(f"     Posts fetched: {posts_fetched}")
                print(f"     Timestamp: {timestamp}")
                print(f"     You can continue with this data or fetch more posts")
        except json.JSONDecodeError as e:
            print(f"❌ Invalid JSON: {e}")
            return []
        except Exception as e:
            print(f"❌ Error loading file: {e}")
            return []
    
    # Show file size if file exists
    if os.path.exists(api_file):
        file_size_mb = os.path.getsize(api_file) / (1024 * 1024)
        print(f"📁 File size: {file_size_mb:.2f} MB")
    
    print(f"\n📊 Step 3: Processing posts and extracting profiles...\n")
    
    # Extract posts
    try:
        edges = data["data"]["xdt_api__v1__feed__user_timeline_graphql_connection"]["edges"]
        total = len(edges)
        
        if total == 0:
            print("⚠️  No posts found in JSON file!")
            print("   Make sure your api_response.json contains post data in the 'edges' array")
            return []
        
        if max_posts and max_posts < total:
            edges = edges[:max_posts]
            print(f"📊 Processing first {len(edges)} posts (out of {total} total)")
        else:
            print(f"📊 Processing all {total} posts from JSON file")
    except KeyError as e:
        print(f"❌ Error: Could not find expected structure - {e}")
        return []
    
    # Extract post codes and filter
    posts = []
    for idx, edge in enumerate(edges, 1):
        node = edge.get("node", {})
        code = node.get("code")
        if not code:
            continue
        
        caption_obj = node.get("caption", {})
        caption = caption_obj.get("text", "") if isinstance(caption_obj, dict) else str(caption_obj)
        
        is_relevant = contains_keyword_api(caption, MUTUAL_FUND_KEYWORDS)
        posts.append({
            "code": code,
            "caption": caption,
            "pk": node.get("pk"),
            "is_relevant": is_relevant
        })
        
        # Debug output for first few posts
        if idx <= 3:
            caption_preview = caption[:100].replace('\n', ' ') if caption else "(no caption)"
            match_status = "✓ MATCH" if is_relevant else "✗ No match"
            print(f"  [{idx}] {match_status}: {code} - {caption_preview}...")
    
    relevant_posts = [p for p in posts if p["is_relevant"]]
    print(f"\n✓ Found {len(relevant_posts)} mutual fund related posts out of {len(posts)} total posts\n")
    
    if not relevant_posts:
        print("⚠️  No mutual fund related posts found!")
        return []
    
    # Initialize instaloader with comment downloading enabled
    print("🔧 Initializing instaloader...")
    loader = instaloader.Instaloader(
        download_pictures=False,
        download_videos=False,
        download_comments=True,  # Enable comments to extract commenter profiles
        save_metadata=False
    )
    
    # Try to load session
    if SESSION_FILE:
        try:
            load_session(loader, SESSION_FILE)
            print(f"✅ Loaded session: {SESSION_FILE}")
        except:
            print("⚠️  Could not load session, continuing without login")
    
    # Extract commenter profiles or post author profiles
    if EXTRACT_COMMENTER_PROFILES:
        print(f"\n💬 Extracting commenter profiles from {len(relevant_posts)} posts...")
        print(f"   Max comments per post: {MAX_COMMENTS_PER_POST_TO_EXTRACT or 'All'}\n")
        profiles = extract_commenter_profiles(loader, relevant_posts)
    else:
        print(f"\n📥 Fetching post author profiles for {len(relevant_posts)} posts...\n")
        profiles = []
        seen_usernames = set()
        
        for idx, post_info in enumerate(relevant_posts, 1):
            code = post_info["code"]
            
            if idx % 5 == 0 or idx == 1:
                print(f"[{idx}/{len(relevant_posts)}] Processing: {code}")
            
            try:
                post = instaloader.Post.from_shortcode(loader.context, code)
                profile = post.owner_profile
                
                username = profile.username
                if username and username not in seen_usernames:
                    seen_usernames.add(username)
                    profiles.append({
                        "username": username,
                        "full_name": profile.full_name or "",
                        "pk": str(profile.userid),
                        "profile_pic_url": profile.profile_pic_url,
                        "is_verified": profile.is_verified,
                        "follower_count": profile.followers,
                        "following_count": profile.followees,
                        "biography": profile.biography or "",
                        "source": "post_author",
                        "post_code": code,
                        "post_caption": post_info["caption"][:200]
                    })
                    print(f"  ✓ Found: @{username}")
                
                # Add delay
                if idx % 3 == 0:
                    time.sleep(2)
            except Exception as e:
                if idx <= 5:
                    print(f"  ⚠️  Error: {str(e)[:50]}")
                continue
    
    print(f"\n✅ Found {len(profiles)} profiles")
    return profiles


def extract_commenter_profiles(loader: instaloader.Instaloader, relevant_posts: List[Dict]) -> List[Dict]:
    """
    Extract commenter profiles from relevant posts.
    
    Args:
        loader: Instaloader instance with comments enabled
        relevant_posts: List of post dictionaries with code and caption
        
    Returns:
        List of commenter profile dictionaries
    """
    profiles = []
    seen_usernames = set()
    total_comments_processed = 0
    
    for idx, post_info in enumerate(relevant_posts, 1):
        code = post_info["code"]
        
        print(f"[{idx}/{len(relevant_posts)}] Processing post: {code}")
        print(f"  Post caption: {post_info['caption'][:80]}...")
        
        try:
            # Get post object
            post = instaloader.Post.from_shortcode(loader.context, code)
            
            # Get post author info for context
            post_author = post.owner_username
            post_url = f"https://www.instagram.com/p/{code}/"
            
            # Extract comments
            comment_count = 0
            comments_found = 0
            
            try:
                for comment in post.get_comments():
                    if MAX_COMMENTS_PER_POST_TO_EXTRACT and comment_count >= MAX_COMMENTS_PER_POST_TO_EXTRACT:
                        break
                    
                    comment_count += 1
                    total_comments_processed += 1
                    
                    # Get commenter profile
                    if comment.owner:
                        commenter_username = comment.owner.username
                        
                        # Skip if we've already seen this commenter
                        if commenter_username and commenter_username not in seen_usernames:
                            seen_usernames.add(commenter_username)
                            
                            try:
                                # Get full profile information
                                commenter_profile = instaloader.Profile.from_username(loader.context, commenter_username)
                                
                                profiles.append({
                                    "username": commenter_username,
                                    "full_name": commenter_profile.full_name or "",
                                    "pk": str(commenter_profile.userid),
                                    "profile_pic_url": commenter_profile.profile_pic_url,
                                    "is_verified": commenter_profile.is_verified,
                                    "follower_count": commenter_profile.followers,
                                    "following_count": commenter_profile.followees,
                                    "biography": commenter_profile.biography or "",
                                    "source": "commenter",
                                    "post_code": code,
                                    "post_url": post_url,
                                    "post_author": post_author,
                                    "post_caption": post_info["caption"][:200],
                                    "comment_text": comment.text[:200] if comment.text else "",
                                    "comment_likes": comment.likes_count if hasattr(comment, 'likes_count') else 0
                                })
                                comments_found += 1
                                print(f"  ✓ Commenter {comments_found}: @{commenter_username}")
                                
                                # Small delay to avoid rate limiting
                                if comments_found % 5 == 0:
                                    time.sleep(1)
                                    
                            except Exception as e:
                                # If we can't get full profile, still add basic info
                                # (username already in seen_usernames, so we add basic entry)
                                profiles.append({
                                    "username": commenter_username,
                                    "full_name": "",
                                    "pk": "",
                                    "profile_pic_url": "",
                                    "is_verified": False,
                                    "follower_count": 0,
                                    "following_count": 0,
                                    "biography": "",
                                    "source": "commenter",
                                    "post_code": code,
                                    "post_url": post_url,
                                    "post_author": post_author,
                                    "post_caption": post_info["caption"][:200],
                                    "comment_text": comment.text[:200] if comment.text else "",
                                    "comment_likes": 0,
                                    "error": f"Could not fetch full profile: {str(e)[:50]}"
                                })
                                comments_found += 1
                                print(f"  ✓ Commenter {comments_found}: @{commenter_username} (basic info only - {str(e)[:30]})")
                                continue
                    
                    # Progress indicator
                    if comment_count % 20 == 0:
                        print(f"    Processed {comment_count} comments, found {comments_found} unique commenters...")
                
                print(f"  ✅ Post {code}: {comment_count} comments processed, {comments_found} unique commenters found")
                
            except Exception as e:
                error_str = str(e).lower()
                if "401" in error_str or "unauthorized" in error_str or "wait a few minutes" in error_str:
                    print(f"  ⚠️  Rate limited while fetching comments. Moving to next post...")
                else:
                    print(f"  ⚠️  Error fetching comments: {str(e)[:100]}")
                continue
            
            # Add delay between posts to avoid rate limiting
            if idx < len(relevant_posts):
                delay = get_delay_with_jitter(DELAY_BETWEEN_POSTS, DELAY_BETWEEN_POSTS_JITTER)
                print(f"  ⏸️  Waiting {delay:.1f}s before next post...\n")
                time.sleep(delay)
            
        except Exception as e:
            error_str = str(e).lower()
            if "401" in error_str or "unauthorized" in error_str or "wait a few minutes" in error_str:
                print(f"  ⚠️  Rate limited! Skipping this post...")
                print(f"  💡 Wait {RATE_LIMIT_COOLDOWN // 60} minutes before trying again\n")
                break
            else:
                print(f"  ⚠️  Error processing post {code}: {str(e)[:100]}")
                continue
    
    print(f"\n📊 Summary:")
    print(f"   Posts processed: {len(relevant_posts)}")
    print(f"   Total comments processed: {total_comments_processed}")
    print(f"   Unique commenters found: {len(profiles)}")
    
    return profiles


# ==================== MAIN EXECUTION ====================

def main():
    """Main function to run the scraper."""
    try:
        # Determine which scraping method to use
        if API_JSON_MODE and API_JSON_FILE:
            # Process API JSON response
            print("📌 API JSON MODE: Processing Instagram API response")
            if EXTRACT_COMMENTER_PROFILES:
                print("   Extracting COMMENTER profiles from posts in API JSON file...")
            else:
                print("   Extracting post author profiles from API JSON file...")
            profiles = extract_profiles_from_api_json(API_JSON_FILE, API_MAX_POSTS)
            
            if profiles:
                # Convert profiles to output format
                if EXTRACT_COMMENTER_PROFILES:
                    # Format for commenter profiles
                    filtered_posts = []
                    for profile in profiles:
                        filtered_posts.append({
                            "username": profile.get("username"),
                            "full_name": profile.get("full_name"),
                            "follower_count": profile.get("follower_count"),
                            "following_count": profile.get("following_count"),
                            "is_verified": profile.get("is_verified"),
                            "biography": profile.get("biography"),
                            "profile_pic_url": profile.get("profile_pic_url"),
                            "source": "commenter",
                            "post_code": profile.get("post_code"),
                            "post_url": profile.get("post_url"),
                            "post_author": profile.get("post_author"),
                            "post_caption": profile.get("post_caption", ""),
                            "comment_text": profile.get("comment_text", ""),
                            "comment_likes": profile.get("comment_likes", 0)
                        })
                    print(f"\n✅ Successfully extracted {len(profiles)} commenter profiles!")
                else:
                    # Format for post author profiles (legacy)
                    filtered_posts = []
                    for profile in profiles:
                        filtered_posts.append({
                            "post_id": profile.get("post_code"),
                            "url": f"https://www.instagram.com/p/{profile.get('post_code')}/",
                            "username": profile.get("username"),
                            "caption": profile.get("post_caption", ""),
                            "source_profile": profile.get("username"),
                            "profile_info": {
                                "full_name": profile.get("full_name"),
                                "follower_count": profile.get("follower_count"),
                                "is_verified": profile.get("is_verified"),
                                "biography": profile.get("biography")
                            }
                        })
                    print(f"\n✅ Successfully extracted {len(profiles)} post author profiles!")
                
                # Save results
                save_results(filtered_posts, OUTPUT_FILE)
                return
            else:
                print("\n⚠️  No profiles found from API JSON")
                return
        elif PROFILE_EXPANSION_MODE and SEED_PROFILES and len([p for p in SEED_PROFILES if p.strip() and not p.strip().startswith('#')]) > 0:
            # Discover profiles from seed accounts, then scrape them (RECOMMENDED)
            print("📌 PROFILE EXPANSION MODE: Discovering mutual fund profiles from seed accounts")
            print("   This automatically finds accounts interested in mutual funds!")
            print("   Works WITHOUT hashtag API - uses profile mentions instead!")
            filtered_posts = scrape_with_profile_expansion(
                seed_profiles=SEED_PROFILES,
                keywords=MUTUAL_FUND_KEYWORDS,
                max_related_per_seed=MAX_RELATED_PROFILES,
                max_posts_per_seed=30,
                max_posts_per_profile=POSTS_PER_HASHTAG
            )
        elif PROFILE_MODE and PROFILES_TO_SCRAPE and len([p for p in PROFILES_TO_SCRAPE if p.strip() and not p.strip().startswith('#')]) > 0:
            # Scrape from manually specified profiles
            print("📌 MANUAL PROFILE MODE: Scraping specified profiles")
            filtered_posts = scrape_multiple_profiles(
                profiles=PROFILES_TO_SCRAPE,
                keywords=MUTUAL_FUND_KEYWORDS,
                max_posts_per_profile=POSTS_PER_HASHTAG
            )
        else:
            print("❌ Error: No seed profiles or profiles configured!")
            print("\n" + "="*60)
            print("📋 SETUP INSTRUCTIONS")
            print("="*60)
            print("\n✅ RECOMMENDED: Profile Expansion Mode")
            print("-" * 60)
            print("The script will:")
            print("  1. Start with seed profiles (known mutual fund accounts)")
            print("  2. Analyze their posts to find @mentions")
            print("  3. Discover profiles that post about mutual funds")
            print("  4. Scrape posts from all discovered profiles")
            print("\nConfiguration:")
            print("  • PROFILE_EXPANSION_MODE = True (already set)")
            print("  • Add 2-5 seed profiles to SEED_PROFILES list:")
            print("     SEED_PROFILES = [")
            print('         "hdfcmutualfund",')
            print('         "sbi_mutual_fund",')
            print('         "iciciprudentialmf",')
            print("     ]")
            print("\n  To find seed profiles:")
            print("  • Search Instagram manually for #mutualfunds")
            print("  • Note down usernames of mutual fund companies")
            print("  • Add them to SEED_PROFILES list")
            print("\n" + "-"*60)
            print("ALTERNATIVE: Manual Profile Mode")
            print("-" * 60)
            print("  • Set: PROFILE_EXPANSION_MODE = False")
            print("  • Add usernames to PROFILES_TO_SCRAPE list")
            print("="*60)
        
        # Print summary
        print("\n" + "=" * 60)
        print("📈 SCRAPING SUMMARY")
        print("=" * 60)
        print(f"Total filtered posts found: {len(filtered_posts)}")
        print("=" * 60)
        
        # Save results
        if filtered_posts:
            save_results(filtered_posts, OUTPUT_FILE)
            print(f"\n✅ Scraping completed successfully!")
            print(f"📄 Found {len(filtered_posts)} posts matching your keywords")
        else:
            print("\n⚠️  No posts found matching the specified keywords")
            print("   Try adjusting keywords or hashtags")
    
    except KeyboardInterrupt:
        print("\n\n⚠️  Scraping interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Fatal error: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()

