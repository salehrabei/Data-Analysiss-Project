from twitter_api import TwitterAPI
import logging

logger = logging.getLogger(__name__)


class TwitterCollector:
    def __init__(self):
        self.api_client = TwitterAPI()

    def get_user_info(self, user_name: str) -> dict:
        try:
            user_info = self.api_client.get_user_info(user_name)
        except Exception as e:
            logger.error(f"Error getting user info for {user_name}: {e}")
            return None
        return user_info["data"]

    def get_user_last_tweets(
        self, user_name: str, user_id: str = None, **kwargs
    ) -> list[dict]:
        try:
            tweets = self.api_client.get_user_last_tweets(
                user_id=user_id, user_name=user_name, **kwargs
            )
        except Exception as e:
            logger.error(f"Error getting user last tweets for {user_name}: {e}")
            return None
        return tweets["data"]["tweets"]
