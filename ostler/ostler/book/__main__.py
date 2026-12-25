import sys

from ostler.cli import main

sys.exit(main(["book", *sys.argv[1:]]))
