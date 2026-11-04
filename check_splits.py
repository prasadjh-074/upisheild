import polars as pl

print("Reading HI-Small_Trans.csv...")
df = pl.scan_csv("HI-Small_Trans.csv") \
       .select(["Timestamp", "Is Laundering"]) \
       .collect()

total_rows = len(df)
train_idx = int(total_rows * 0.60)
val_idx = int(total_rows * 0.80)

start_time = df[0, "Timestamp"]
train_cutoff = df[train_idx, "Timestamp"]
val_cutoff = df[val_idx, "Timestamp"]
end_time = df[-1, "Timestamp"]

total_laundering = df["Is Laundering"].sum()

print("\n" + "="*45)
print("DATASET TIME-ORDERED SPLIT SUMMARY")
print("="*45)
print(f"Total Transactions : {total_rows:,}")
print(f"Total Laundering   : {total_laundering:,} (Base rate: {total_laundering/total_rows:.4%})")
print(f"Start Time         : {start_time}")
print(f"Train Split (60%)  : {start_time}  -->  {train_cutoff}")
print(f"Val Split   (20%)  : {train_cutoff}  -->  {val_cutoff}")
print(f"Test Split  (20%)  : {val_cutoff}  -->  {end_time}")
print("="*45)