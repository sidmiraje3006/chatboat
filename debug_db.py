from chatbot import normalize_sqlite_uri, run_query, extract_schema
uris=['sqlite:///data/northwind.sqlite','sqlite:///data/modern_northwind_dw.sqlite']
for uri in uris:
    print('uri', uri, 'norm', normalize_sqlite_uri(uri))
    schema, err = extract_schema(uri)
    print('schema err', err)
    print('sample schema', schema[:150] if schema else 'None')
    df, err = run_query(uri, 'select name from sqlite_master where type="table";')
    print('query err', err)
    print('rows', len(df) if df is not None else 'None')
