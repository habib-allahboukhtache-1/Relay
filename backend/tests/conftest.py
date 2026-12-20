import os

os.environ.setdefault("RELAY_REQUIRE_API_AUTH", "false")
os.environ.setdefault("RELAY_RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("RELAY_AUTH_RATE_LIMIT_PER_MINUTE", "1000")

# Point the application at the disposable test database before relay settings
# are imported by any test module.
if test_database_url := os.environ.get("RELAY_TEST_DATABASE_URL"):
    os.environ["RELAY_DATABASE_URL"] = test_database_url
