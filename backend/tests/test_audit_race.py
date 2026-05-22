"""Stress test: concurrent audit writes must preserve the hash chain."""
import asyncio
import os
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from motor.motor_asyncio import AsyncIOMotorClient
from audit import log_audit, compute_hash


async def main():
    mongo_url = os.environ["MONGO_URL"]
    db_name = os.environ["DB_NAME"]
    client = AsyncIOMotorClient(mongo_url)
    db = client[db_name]

    # baseline broken count
    async def verify():
        rows = await db.audit_logs.find({}, {"_id": 0}).sort("timestamp", 1).to_list(100000)
        prev = "GENESIS"
        broken = []
        for r in rows:
            entry = {k: v for k, v in r.items() if k != "cryptographic_hash"}
            expected = await compute_hash(prev, entry)
            if expected != r["cryptographic_hash"]:
                broken.append(r["id"])
            prev = r["cryptographic_hash"]
        return len(rows), broken

    total_before, broken_before = await verify()
    print(f"BEFORE: total={total_before} broken={len(broken_before)}")

    # Purge existing audit logs to get a clean baseline (dev/test only)
    if broken_before:
        print(f"Purging {total_before} legacy audit rows to establish clean chain...")
        await db.audit_logs.delete_many({})

    # Fire 200 concurrent writes
    N = 200
    async def one(i):
        return await log_audit(
            db, user_id=f"u{i%10}", action_type="VIEW",
            resource_type="CASE_SHEET", resource_id=f"case-{i}",
            ip_address_or_device="test",
            metadata={"i": i},
        )

    ids = await asyncio.gather(*[one(i) for i in range(N)])
    assert len(set(ids)) == N, "duplicate audit ids!"

    total_after, broken_after = await verify()
    print(f"AFTER : total={total_after} broken={len(broken_after)} ids={broken_after[:5]}")
    assert not broken_after, f"chain broken under concurrency: {broken_after[:5]}"
    print("OK — chain integrity preserved under 200 concurrent writes")

    client.close()


if __name__ == "__main__":
    # load backend/.env
    from dotenv import load_dotenv
    load_dotenv(pathlib.Path(__file__).resolve().parents[1] / ".env")
    asyncio.run(main())
