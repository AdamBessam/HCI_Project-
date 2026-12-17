"""Create a participant session from the command line (the admin page does the same, with more options).

Usage, from the repo root:
    python scripts/create_session.py                       # next participant number, default assignment
    python scripts/create_session.py --order C --rotation 2  # override the assignment
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlmodel import Session  # noqa: E402

from backend import config  # noqa: E402
from backend.counterbalance import FORM_ROTATIONS, MCQ_ORDERS, ORDERS  # noqa: E402
from backend.db import begin_write, create_tables, engine  # noqa: E402
from backend.network import lan_ip  # noqa: E402
from backend.sessions import create_participant  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a participant session")
    parser.add_argument("--number", type=int, help="participant number (default: next unused number)")
    mcq = config.PROTOCOL_VERSION == config.MCQ_PROTOCOL
    parser.add_argument("--order", choices=MCQ_ORDERS if mcq else sorted(ORDERS), help="override the assigned order")
    parser.add_argument("--rotation", type=int, choices=FORM_ROTATIONS if mcq else range(3), help="override the rotation")
    parser.add_argument("--pilot", action="store_true", help="mark the session as a pilot, including at full duration")
    args = parser.parse_args()

    create_tables()
    with Session(engine) as db:
        begin_write(db)
        try:
            participant = create_participant(
                db, number=args.number, order_letter=args.order, rotation=args.rotation, is_pilot=args.pilot
            )
        except ValueError as error:
            parser.error(str(error))
        db.commit()
        db.refresh(participant)

        print(f"Participant {participant.code}: order {participant.order_letter}, rotation {participant.rotation}")
        for block_index, (version, subtopic) in enumerate(participant.blocks, start=1):
            print(f"  block {block_index}: {version:<13} {subtopic}")
        print(f"  {participant.protocol_version}, pilot={participant.is_pilot}, TIME_SCALE={participant.time_scale}")
        print()
        print(f"Participant's laptop (run.py):  http://{lan_ip()}:8000/s/{participant.token}")
        print(f"This laptop (run.py):           http://localhost:8000/s/{participant.token}")
        print(f"Development (make dev):         http://localhost:5173/s/{participant.token}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
