# We will be using praw for this task
import praw
from dotenv import load_dotenv
import pandas as pd
import os

load_dotenv()

client_id = os.getenv("REDDIT_CLIENT_ID")
client_secret = os.getenv("REDDIT_CLIENT_SECRET")
reddit = praw.Reddit(
    client_id = client_id,
    client_secret = client_secret,
    user_agent = "Intern"
)

# Subreddits - MutualfundsIndia, IndiaInvestments, IndianStockMarket, personalfinanceindia, mutualfunds

subreddit = reddit.subreddit('MutualfundsIndia')


# .display_name to display the name of the reddit


#.title se scrapte the title of the subreddit



# .description se scrape the description of the subreddit

data = []

for post in subreddit.top(limit = 5):
    data.append({
        "Type": 'Post',
        'Post_ID': post.id,
        'Post_Title': post.title,
        'Author': post.author.name if post.author else 'unknown',
        'Timestamp': post.created_utc,
        'Text': post.selftext,
        'Score': post.score,
        'Total_comments': post.num_comments,
        'Post_URL': post.url
    })
    if post.num_comments > 0:
        post.comments.replace_more(limit= 5)
        for comment in post.comments.list():
            data.append({
                'Type': 'Comment',
                'Post_id': post.id,
                'Comment_Title': post.title,
                'Author': comment.author.name if comment.author else 'Unknown',
                'Timestamp': pd.to_datetime(comment.created_utc, unit='s'),
                'Text': comment.body,
                'Score': comment.score,
            })


structured_data = pd.DataFrame(data)

print(structured_data.shape)

