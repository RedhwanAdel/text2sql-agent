from text2sql.db.schema_indexer import build_index_incremental


def main():
    stats = build_index_incremental()
    print(
        f"إجمالي الجداول: {stats['total_tables']} | "
        f"مُحدَّثة/جديدة: {stats['updated_or_new']} | "
        f"محذوفة: {stats['removed']}"
    )


if __name__ == "__main__":
    main()
