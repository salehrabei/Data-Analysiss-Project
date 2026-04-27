import os
import requests
from typing import Any


class TwitterAPI:
    ROOT_BASE_URL = "https://api.twitterapi.io/twitter"
    USER_BASE_URL = f"{ROOT_BASE_URL}/user"
    TWEETS_URL = f"{ROOT_BASE_URL}/tweets"
    TWEET_BASE_URL = f"{ROOT_BASE_URL}/tweet"

    def __init__(self):
        self.api_key = os.getenv("TWITTER_API_KEY")
        self.headers = {"X-API-Key": self.api_key}

    def _get(self, url: str, params: dict[str, Any]) -> Any:
        response = requests.get(url, headers=self.headers, params=params)
        response.raise_for_status()
        return response.json()

    def get_user_last_tweets(
        self,
        user_id: str | None = None,
        user_name: str | None = None,
        cursor: str | None = None,
        include_replies: bool = True,
    ) -> list[dict]:
        """
        Get the last tweets for a user.
        """
        url = f"{self.USER_BASE_URL}/last_tweets"
        params = {}

        if user_id is not None:
            params["userId"] = user_id
        elif user_name is not None:
            params["userName"] = user_name
        else:
            raise ValueError("Either user_id or user_name must be provided")

        if cursor is not None:
            params["cursor"] = cursor

        params["includeReplies"] = str(include_replies).lower()

        return self._get(url, params)

    def get_user_info(self, user_name: str) -> dict:
        """
        Get the info for a user.

        Args:
            user_name: The name of the user to get the info for.

        Returns:
            A dictionary containing the info for the user.
        """
        url = f"{self.USER_BASE_URL}/info"
        params = {"userName": user_name}
        return self._get(url, params)

    def get_tweets_by_ids(self, tweet_ids: list[str] | str) -> dict:
        """
        Get tweets by their IDs.

        Args:
            tweet_ids: A list of tweet IDs or a comma-separated string of IDs.

        Returns:
            A dictionary containing the tweets response.
        """
        url = self.TWEETS_URL

        if isinstance(tweet_ids, list):
            tweet_ids_value = ",".join(tweet_ids)
        else:
            tweet_ids_value = tweet_ids

        params = {"tweet_ids": tweet_ids_value}

        return self._get(url, params)

    def get_tweet_replies(
        self,
        tweet_id: str,
        since_time: int | None = None,
        until_time: int | None = None,
        cursor: str | None = None,
    ) -> dict:
        """
        Get replies for a tweet.

        Args:
            tweet_id: The original tweet ID to get replies for.
            since_time: Optional unix timestamp (seconds) for replies on or after this time.
            until_time: Optional unix timestamp (seconds) for replies before this time.
            cursor: Optional cursor for pagination. First page is "".

        Returns:
            A dictionary containing the tweet replies response.
        """
        url = f"{self.TWEET_BASE_URL}/replies"
        params = {"tweetId": tweet_id}

        if since_time is not None:
            params["sinceTime"] = str(since_time)

        if until_time is not None:
            params["untilTime"] = str(until_time)

        if cursor is not None:
            params["cursor"] = cursor

        return self._get(url, params)

    def get_tweet_replies_v2(
        self,
        tweet_id: str,
        query_type: str = "Relevance",
        cursor: str | None = None,
    ) -> dict:
        """
        Get replies for a tweet (V2). Supports sorting by Relevance (default), Latest, or Likes

        Args:
            tweet_id: The tweet ID to get replies for.
            cursor: Optional cursor for pagination. First page is "".
            query_type: Optional sort order for replies. One of "Relevance", "Latest", "Likes".

        Returns:
            A dictionary containing the tweet replies response.
        """
        url = f"{self.TWEET_BASE_URL}/replies/v2"
        params = {"tweetId": tweet_id}

        if query_type is not None:
            params["queryType"] = query_type

        if cursor is not None:
            params["cursor"] = cursor

        return self._get(url, params)

    def get_tweet_quotes(
        self,
        tweet_id: str,
        since_time: int | None = None,
        until_time: int | None = None,
        include_replies: bool = True,
        cursor: str | None = None,
    ) -> dict:
        """
        Get quotes for a tweet.

        Args:
            tweet_id: The tweet ID to get quotes for.
            since_time: Optional unix timestamp (seconds) for quotes on or after this time.
            until_time: Optional unix timestamp (seconds) for quotes before this time.
            include_replies: Whether to include replies in the results. Default is True.
            cursor: Optional cursor for pagination. First page is "".

        Returns:
            A dictionary containing the tweet quotes response.
        """
        url = f"{self.TWEET_BASE_URL}/quotes"
        params = {"tweetId": tweet_id}

        if since_time is not None:
            params["sinceTime"] = str(since_time)

        if until_time is not None:
            params["untilTime"] = str(until_time)

        if include_replies is not None:
            params["includeReplies"] = str(include_replies).lower()

        if cursor is not None:
            params["cursor"] = cursor

        return self._get(url, params)

    def get_tweet_retweeters(
        self,
        tweet_id: str,
        cursor: str | None = None,
    ) -> dict:
        """
        Get retweeters for a tweet.

        Args:
            tweet_id: The tweet ID to get retweeters for.
            cursor: Optional cursor for pagination. First page is "".

        Returns:
            A dictionary containing the tweet retweeters response.
        """
        url = f"{self.TWEET_BASE_URL}/retweeters"
        params = {"tweetId": tweet_id}

        if cursor is not None:
            params["cursor"] = cursor

        return self._get(url, params)

    def get_tweet_thread_context(
        self,
        tweet_id: str,
        cursor: str | None = None,
    ) -> dict:
        """
        Get the thread context for a tweet.

        Args:
            tweet_id: The tweet ID to get thread context for. Can be a reply or original tweet.
            cursor: Optional cursor for pagination. First page is "".

        Returns:
            A dictionary containing the tweet thread context response.
        """
        url = f"{self.TWEET_BASE_URL}/thread_context"
        params = {"tweetId": tweet_id}

        if cursor is not None:
            params["cursor"] = cursor

        return self._get(url, params)

    def get_article(self, tweet_id: str) -> dict:
        """
        Get an article by tweet ID.

        Args:
            tweet_id: The tweet ID of the article.

        Returns:
            A dictionary containing the article response.
        """
        url = f"{self.ROOT_BASE_URL}/article"
        params = {"tweet_id": tweet_id}

        return self._get(url, params)

    def advanced_search(
        self,
        query: str,
        query_type: str = "Latest",
        cursor: str | None = None,
    ) -> dict:
        """
        Advanced search for tweets.

        Args:
            query: The search query string.
            query_type: The query type to search for. One of "Latest" or "Top". Default is "Latest".
            cursor: Optional cursor for pagination. First page is "".

        Returns:
            A dictionary containing the tweets search response.
        """
        url = f"{self.TWEET_BASE_URL}/advanced_search"
        params = {
            "query": query,
            "queryType": query_type,
        }

        if cursor is not None:
            params["cursor"] = cursor

        return self._get(url, params)
