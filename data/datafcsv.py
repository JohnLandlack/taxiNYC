import pandas as pd

# Učitavamo samo prvih 10 redova!
df_mali = pd.read_csv("taxi_podaci.csv", nrows=10)

# Prikazujemo kolone i podatke
print(df_mali.head())