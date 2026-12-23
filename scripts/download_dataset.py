from pathlib import Path

Path("data/raw").mkdir(parents=True, exist_ok=True)
print("""Download these two Region 5 archives and extract their CSV files to data/raw/.
Requests (Day 30)
https://drive.google.com/file/d/102AFIHkEQHuvG8-hZeWHVFqXeeI-a8xS/view
Cold starts (keep Day 30 or the complete table with its day column)
https://drive.google.com/file/d/1ah7nj5fyedMpOeaFgNVA7oMx3815D8BZ/view
Schema and citation
https://github.com/sir-lab/data-release/blob/main/README_data_release_2025.md""")
