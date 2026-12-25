"""실행 진입점: python main.py commit | pr"""
import sys

from gitgen.cli import main

if __name__ == "__main__":
    sys.exit(main())
