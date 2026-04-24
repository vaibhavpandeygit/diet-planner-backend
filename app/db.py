from flask import current_app, g
from pymongo import ASCENDING, MongoClient


def get_db():
    if "mongo_client" not in g:
        g.mongo_client = MongoClient(current_app.config["MONGO_URI"])
        g.db = g.mongo_client.get_default_database()
    return g.db


def close_db(e=None):
    client = g.pop("mongo_client", None)
    if client is not None:
        client.close()


def ensure_indexes(db):
    db.users.create_index("email", unique=True)
    db.profiles.create_index("user_id", unique=True)
    db.weekly_plans.create_index([("user_id", ASCENDING), ("week_start", ASCENDING)])
    db.daily_checkins.create_index(
        [("user_id", ASCENDING), ("date", ASCENDING)], unique=True
    )
    db.user_stats.create_index("user_id", unique=True)
    db.daily_quotes.create_index(
        [("user_id", ASCENDING), ("date", ASCENDING)], unique=True
    )
