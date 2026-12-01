"""Run from backend: python -m scripts.check_drive. No patient files are uploaded."""
from app.services.file_storage import DriveStorage


def main():
    storage = DriveStorage()
    storage.verify_folder()
    print("Configured Drive folder is writable and has no public/domain-wide permissions.")
    print("Files visible to this app:", len(storage.list_files()))


if __name__ == "__main__":
    main()
