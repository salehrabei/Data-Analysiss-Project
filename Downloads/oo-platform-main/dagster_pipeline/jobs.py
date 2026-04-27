from dagster import define_asset_job, AssetSelection

full_news_pipeline = define_asset_job(
    name="full_news_pipeline",
    description="Full: Collect → Process → MongoDB → ChromaDB → Redis",
    selection=AssetSelection.all(),
)


collect_and_store_job = define_asset_job(
    name="collect_and_store",
    description="Collect → Process → MongoDB only",
    selection=AssetSelection.groups(
        "01_ingestion", "02_processing", "03_storage"
    ),
)


vectorize_only_job = define_asset_job(
    name="vectorize_only",
    description="ChromaDB ingestion only",
    selection=AssetSelection.groups("04_vectorization"),
)