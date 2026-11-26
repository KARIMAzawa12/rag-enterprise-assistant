import sys

from src.vectorstore.store import get_collection

get_collection().delete(where={"source": sys.argv[1]})
print("Supprimé de l'index :", sys.argv[1])