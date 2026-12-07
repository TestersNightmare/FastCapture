"""Start FastCapture from a checkout or the packaged Windows executable."""
import sys

from fastcapture.app.application import main


if __name__ == "__main__":
    sys.exit(main(sys.argv))
