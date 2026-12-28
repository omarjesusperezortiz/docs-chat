"""Build the search index: `python -m docs_chat.ingest`."""

from docs_chat.setup import DOCS_DIR, build_index

if __name__ == "__main__":
    print(f"Indexed {build_index()} chunks from {DOCS_DIR}")
