from collector import TwitterCollector
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


def main():
    collector = TwitterCollector()
    # user_info = collector.get_user_info("AJABreaking")
    tweets = collector.get_user_last_tweets(user_name="RassdNewsN")
    for key, value in tweets[0].items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
