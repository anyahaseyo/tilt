import os

# Tests never touch the real hand-history database.
os.environ["TILT_DB"] = ":memory:"
