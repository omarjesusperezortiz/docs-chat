import os
import tempfile

# Importing docs_chat.api opens the question log. Tests must not open the real one.
os.environ["DOCS_CHAT_LOG"] = os.path.join(tempfile.mkdtemp(), "questions.db")
