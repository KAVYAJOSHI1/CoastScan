import boto3
import psycopg2

# ---- AWS CONFIG ----
DB_HOST = "sih-db.cvcmoqku6w26.ap-south-1.rds.amazonaws.com"
DB_NAME = "postgres"
DB_USER = "postgres"
DB_PASS = "REDACTED_DB_PASSWORD"

BUCKET = "kavya-sih-uploads"

# ---- Connect to PostgreSQL ----
conn = psycopg2.connect(
    host=DB_HOST,
    database=DB_NAME,
    user=DB_USER,
    password=DB_PASS
)
cur = conn.cursor()

print("⏳ Fetching first 40 entries...")

# 1️⃣ FETCH FIRST 40 IMAGE URLs + IDs
cur.execute("""
    SELECT id, image_url 
    FROM sand_api_sandsample
    ORDER BY id ASC
    LIMIT 40;
""")
rows = cur.fetchall()

if len(rows) == 0:
    print("❌ No rows found! Exiting.")
    exit()

ids = [row[0] for row in rows]
image_urls = [row[1] for row in rows]

print("🗑 Deleting DB rows:", ids)

# ---- Extract S3 keys ----
def extract_key(url):
    return url.split(".amazonaws.com/")[1]

s3_keys = [extract_key(url) for url in image_urls]

# ---- Delete from S3 ----
s3 = boto3.client("s3")

for key in s3_keys:
    print("🗑 Removing S3 object:", key)
    try:
        s3.delete_object(Bucket=BUCKET, Key=key)
    except Exception as e:
        print("⚠ Could NOT delete:", key, "Reason:", e)

# ---- Delete from PostgreSQL ----
cur.execute("""
    DELETE FROM sand_api_sandsample
    WHERE id = ANY(%s);
""", (ids,))
conn.commit()

print("✅ DONE — Deleted first 40 entries from DB + S3")

cur.close()
conn.close()
