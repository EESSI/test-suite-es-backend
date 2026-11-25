The dashboard frontend currently uses these API endpoints:

`/_studies`
-----------

Get studies

```
{
    "studies": [
        {
            "name": <string>,
            "startdate": <string>                       # "Mon, 20 Apr 2026 00:00:00 GMT"
            "user": <string>                            # User that imported the study
        },
        ...
    ]
}
```

`/tests`
--------

Retrieve test groups, possibly restricted to a specific study

With options: `/tests[?study=<study>]`

```
{
    "tests": {
        "size": <int>,                                      # Number of different group entries
        "tests": [                                          # XXX this should really be called "groups"
            {
                "key": <string>,
                "name": <string>,                           # XXX Always same as key, and not used by the frontend
                "doc_count": <int>                          # Number of test records in the group
            },
            ...
        ]
    }
}
```

Note: the frontend displays these in the order in which they are provided
    
    
`/tests/<group>`
----------------

Retrieve tests present within a specific group, possibly restricted 
to a specific study

With options: `/tests/<group>[?study=<study>]`

```
{
    "tests": {
        "size": <int>,                                      # Number of different test entries
        "tests": [
            {
                "key": <string>,
                "name": <string>,                           # XXX Always same as key, and not used by the frontend
                "doc_count": <int>                          # Number of test records
            },
            ...
        ]
    }
}
```

Note: the frontend displays these in the order in which they are provided


`/tests/<group>/<test>/_software_stack`
---------------------------------------

Get software stacks for a specific set of test results

With options: `/tests/<group>/<test>/_software_stack[?study=<study>&min_timestamp=<ts>&max_timestamp=<ts>]`

```
{
    "software_stacks": [
        <string>,
        <string>,
        ...
    ]
}
```


`/tests/<group>/<test>/_params`
-------------------------------

Get test parameters used for a specific set of test results

With options: `/tests/<group>/<test>/_params[?study=<study>&min_timestamp=<ts>&max_timestamp=<ts>]`

```
{
    "doc_count": <int>,                                 # Number of total test records (XXX so not # of params)
    "parameters": [
        {
            "name": <string>,
            "type": <string>,                           # str, int
            "has_missing": <bool>,
            "values": [ <string>, ... ]                 # XXX Even if the values are of type int, they are listed as strings
        },
        ...
    ]
}
```


`/tests/<group>/<test>/_timeseries`
-----------------------------------

Get datapoints for a specific set of test results

With options: `/tests/<group>/<test>/_timeseries[?study=<study>&min_timestamp=<ts>&max_timestamp=<ts>]`
    
```
{
    "doc_count": <int>,                                 # Number of total test records (XXX so not # of params)
    "timeseries": [                                     # XXX Records or datapoints would be a better name, as there is no real time series (only implicitly)
        {
            "id": <int|string>,                         # int for SURF, string for EESSI
            "timestamp": <string>                       # 2026-07-08T22:00:00
            "study": <string>,
            
            "name": <string>,
            "description": <string>,                    # Short description of the test
            "file": <string>,                           # Python file containing the test, path local to repo
            "git_link": <string>,                       # URL to test code in repo
            "maintainers": [<string>, ...],
            "tags": [<string>, ...],
            "test_suite_branch": <string|null>,
            "test_suite_commit": <string|null>,
            "test_suite_version": <string|null>,

            "system": <string>,
            "environment": <string>,
            "software_stack": <string>,
            "is_production_software_stack": <int>,      # 0 or 1
            "test_parameters": [
                {
                    "name": <string>,
                    "value": <string|int|float>
                },
                ...
            ],

            "result": <string>,                         # success, failure, failed, abort, aborted, skip, skipped
            "fail_phase": <string|null>,                # startup, compile_wait, run, sanity, cleanup
            "fail_reason": <string|null>,
            "nodes": [<string>, ...],                   # The node(s) where the test ran, can be empty list
        
            "performance_variables": [
                {
                    "name": <string>,
                    "reference": <float|null>,
                    "thres_lower": <float|null>,
                    "thres_upper": <float|null>,
                    "unit": <string>,
                    "value": <float|int>,
                },
                ...
            ],

            # XXX the SURF results from the ES instance seem to have many more fields
        },
        ...
    ]
}
```


URL parameters
--------------

* `study`
    Restrict the results to a specific study.
    
    Note: using `study=default` is different from not specifying the study!
    The latter will include all studies.
    
* `min_timestamp`/`max_timestamp`
    Timestamps should have the format `2026-07-08T22:00:00Z`
    and specify a time in UTC


Errors
------

All errors are returned as JSON, with the HTTP status code repeated in the body:

```
{
    "status": <int>,
    "error": <string>,                                  # Reason phrase, e.g. "Bad Request"
    "message": <string>
}
```

* `400` An invalid URL parameter or path segment, e.g. a malformed timestamp
* `404` Unknown endpoint
* `502` Elasticsearch returned an error, e.g. for a missing index
* `503` Elasticsearch could not be reached
* `500` Any other server error