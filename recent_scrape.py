import json
import time
import os
import tweepy
import dotenv
from dotenv import load_dotenv

load_dotenv()

bearer_token = os.getenv("BEARER_TOKEN")

tweet = []
client1 = tweepy.Client(bearer_token = bearer_token)
count = 0

query = "#mutualfunds -is:retweet -is:reply"
for tweets in tweepy.Paginator(client1.search_recent_tweets, query = query, tweet_fields = ["text"], max_results = 50):
    if not tweets.data:
        continue
    for response in tweets.data:
        tweet.append({
            "id":response.id,
            "text": response.text,
            "author_id": response.author_id
        })


with open("scraped_data_twitter.json", "w", encoding = "utf-8") as f:
    json.dump(tweet, f, indent = 4)

