{# 取得したファイルの記録 (data/abr/source_file.parquet、main.py が書く)。取得したままの形 #}

{{ config(materialized='table') }}

select * from read_parquet('data/abr/source_file.parquet')
