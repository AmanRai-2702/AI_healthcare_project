import os

# Never connect tests to the user's configured database.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["ENVIRONMENT"] = "development"
os.environ["JWT_SECRET_KEY"] = "synthetic-tests-only-secret-with-more-than-32-characters"
