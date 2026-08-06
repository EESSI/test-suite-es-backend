
#!/usr/bin/env python
import os, json, re
from elasticsearch import Elasticsearch
from flask import Flask, jsonify, request
from werkzeug.exceptions import BadRequest

#print(os.environ['ES_API_KEY'])
ES_API_KEY = os.environ['ES_API_KEY']
ES_VERIFY_CERTS = os.environ.get('ES_VERIFY_CERTS', '') == "YES"
ES_URL = os.environ.get('ES_URL', 'https://145.38.194.99:80/')
ES_INDEX = os.environ.get('ES_INDEX', 'eessi')
ES_API_VERSION = os.environ.get('ES_API_VERSION', 'eessi')

STUDY_REGEXP = r'[A-Za-z0-9\.\-_]+'
GROUP_REGEXP = r'[A-Za-z0-9_-]+'
TEST_REGEXP = r'[A-Za-z0-9_-]+'
TIMESTAMP_REGEXP = r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z'



def get_request_argument(name, regexp):
    value = request.args.get(name)
    if value is None:
        return value
    m = re.match(regexp, value)
    if m is None:
        raise BadRequest('Value "%s" for parameter %s does not adhere to regexp "%s"' % (value, name, regexp))
    return m.group(0)


def validate_request_argument(name, value, regexp):
    if value is None:
        return value
    m = re.match(regexp, value)
    if m is None:
        raise BadRequest('Value "%s" for parameter %s does not adhere to regexp "%s"' % (value, name, regexp))
    return m.group(0)


# The ElasticSearch UI is at http://145.38.194.99:443/
# Note: the CONNECTION for the ElasticSearch UI is using http and thus INSECURE!

# Connect to the query
client = Elasticsearch(ES_URL,
                       api_key=ES_API_KEY,
                       verify_certs=ES_VERIFY_CERTS)

app = Flask(__name__)

@app.route("/reframe-api/_studies")
def studies():
    resp = client.search(index=ES_INDEX,
                             aggs={
                                 "unique_values": {
                                     "terms": {"field": "study.keyword", "size": 1000}
                                 }
                             },
                             size=0)
    studies = [bucket["key"] for bucket in resp["aggregations"]["unique_values"]["buckets"]]
    if len(studies) == 0:
        studies = ["default"]
    return jsonify(studies)


@app.route("/reframe-api/tests")
def groups():
    study = get_request_argument('study', STUDY_REGEXP)
    if not study:
        study = "default"
    if ES_API_VERSION == "eessi":
        # study ignored here
        r = client.search(index=ES_INDEX,
                          aggs={
                              "group_counts": {
                                  "terms": {
                                      "field": "short_test_name.enum",
                                      "size": 100
                                  }
                              }
                          },
                          size=10000,
                          _source=False
                          ).body

        total_count = 0
        for bucket in r['aggregations']['group_counts']['buckets']:
            total_count += bucket['doc_count']

        res = dict(
            tests=dict(
                tests=[
                dict(key="EESSI", name="EESSI", doc_count=total_count)
                ]
            )
        )
        return jsonify(res)
    else:
        resp = client.search(index=ES_INDEX,
                             size=0,
                             query={
                                 "bool": {
                                     "filter": [
                                         {"term": {"study.keyword": study}},
                                     ],
                                     "must_not": [
                                         {"term": {"marked_faulty": True}}
                                     ]
                                 }
                             },
                             aggs={
                                 "group_counts": {
                                     "terms": {"field": "name.keyword", "size": 1000}
                                 }
                             },
                             )
        return jsonify({"study": study,
                        "groups": resp['aggregations']['group_counts']['buckets']})


@app.route("/reframe-api/tests/<group>")
def tests_in_a_group(group):
    study = get_request_argument('study', STUDY_REGEXP)
    group = validate_request_argument('group', group, GROUP_REGEXP)
    if not study:
        study = "default"
    if ES_API_VERSION == "eessi":
        # Ignored atm
        # study and group
        r = client.search(index=ES_INDEX,
                          query={
                              "wildcard": {
                                  "short_test_name.enum": {
                                      "value": group+"_*"
                                  }
                              }
                          },
                          aggs={
                              "test_counts": {
                                  "terms": {
                                      "script": {
                                          # short_test_name == "<group>_...."
                                          "inline": "doc['short_test_name.enum'].getValue().substring(%d)" % (len(group)+1)
                                      },
                                      "size": 100
                                  }
                              }
                          },
                          size=1000,
                          _source=False,
                          ).body
        tests = []
        total_count = 0
        for bucket in r['aggregations']['test_counts']['buckets']:
            name = bucket['key']
            n = bucket['doc_count']
            total_count += n
            tests.append(dict(key=name, name=name, doc_count=n))

            tests.sort(key=lambda e: e['name'])

            res = dict(
                tests=dict(
                    size=len(tests),
                    tests=tests
                )
            )
            return jsonify(res)
    else:
        resp = client.search(index=ES_INDEX,
                             size=0,
                             query={
                                 "bool": {
                                     "filter": [
                                         {"term": {"study.keyword": study}},
                                         {"term": {"name.keyword": group}},
                                     ],
                                     "must_not": [
                                         {"term": {"marked_faulty": True}}
                                     ]
                                 }
                             },
                             aggs={
                                 "group_counts": {
                                     "terms": {"field": "subname.keyword", "size": 1000}
                                 }
                             },
                             )
        return jsonify({"study": study,
                        "groups": resp['aggregations']['group_counts']['buckets']})


def get_consolidated_param_type(values):
    str_match = False
    float_match = False
    int_match = False
    for value in values:
        try:
            int(value)
            int_match = True
        except ValueError:
            try:
                float(value)
                float_match = True
            except ValueError:
                str_match = True
    if int_match:
        if str_match:
            return "mixed"
        elif float_match:
            return "float"  # int and float values -> float
        else:
            return "int"
    else:
        if float_match:
            if str_match:
                return "mixed"
            else:
                return "float"
        else:
            return "str"


def add_timestamp_to_query(min_timestamp, max_timestamp, q):
    ts = {}
    if min_timestamp is not None:
        ts['gte'] = min_timestamp
    if max_timestamp is not None:
        ts['lte'] = max_timestamp

    if len(ts) > 0:
        if "bool" in q:
            q['bool'].update({
                'must': [
                    { 'range': {'timestamp': ts } }
                ]})
        else:
            q = {
                'bool': {
                    'must': [
                        q,
                        { 'range': {'timestamp': ts } }
                    ]
                }
            }
    return q


@app.route("/reframe-api/tests/<group>/<test>/_params")
def test_params(group, test):
    # https://monitor.hpcv-performanc.src.surf-hosted.nl/reframe-api/tests/CUDA/CUFFT/_params

    min_timestamp = get_request_argument('min_timestamp', TIMESTAMP_REGEXP)
    max_timestamp = get_request_argument('max_timestamp', TIMESTAMP_REGEXP)
    # Ignored atm
    study = get_request_argument('study', STUDY_REGEXP)

    group = validate_request_argument('group', group, GROUP_REGEXP)
    test = validate_request_argument('test', test, TEST_REGEXP)

    if not study:
        study = "default"

    # XXX might need nested datatype for this type of query
    """
    r = client.search(index=ES_INDEX, 
       query={
             "wildcard": {
               "short_test_name.enum": {
                 "value": group+"_"+test
               }
             }
       },

       aggs={
         "parameters": {
            "terms": {
              "field": "test_parameters.name.enum"
            },
            "aggs": {
              "value_counts": {
                  "terms": {
                      "field": "test_parameters.value.enum"
                  }
              }
            }
         }
       },

       _source=False,
    ).body
    """

    # XXX for now retrieve full documents and process them...
    # todo: merge el versions
    if ES_API_VERSION == "eessi":
        q = {
            "wildcard": {
                "short_test_name.enum": { "value": group+"_"+test }
            }
        }
    else:
        q = {
            "bool": {
                "filter": [
                    {"term": {"study.keyword": study}},
                    {"term": {"name.keyword": group}},
                    {"term": {"subname.keyword": test}}
                ]
            }
        }

    q = add_timestamp_to_query(min_timestamp, max_timestamp, q)
    # print('QUERY:', q)
    # return jsonify({"q": q})
    occurring_parameters = set()
    occurring_parameter_values = {}
    occurring_parameter_counts = {}
    total_count = 0

    search_after = None

    while True:
        # todo: check if this aggregation can be implemented server side !!!
        r = client.search(
            index=ES_INDEX,
            query=q,
            size=10000,
            search_after=search_after,
            _source=["test_parameters"])

        hits = r['hits']['hits']

        for hit in hits:
            source = hit['_source']
            for tp in source['test_parameters']:
                name = tp['name']
                value = tp['value']
                occurring_parameters.add(name)
                if name not in occurring_parameter_values:
                    occurring_parameter_values[name] = set([value])
                    occurring_parameter_counts[name] = 1
                else:
                    occurring_parameter_values[name].add(value)
                    occurring_parameter_counts[name] += 1

        total_count += len(hits)

        if len(hits) < 10000 or (len(hits) >= 1 and 'sort' not in hits[-1]):
            break

        search_after = hits[-1]['sort']

    parameters = []
    for pname in occurring_parameters:        
        # Determine type
        values = sorted(occurring_parameter_values[pname])
        p = {'name': pname, 'type': get_consolidated_param_type(values),
            'values': values, 'has_missing': occurring_parameter_counts[pname] < total_count}
        parameters.append(p)

    res = dict(
        parameters=parameters,
    )
    return jsonify(res)


@app.route("/reframe-api/tests/<group>/<test>/_timeseries")
def test_timeseries(group, test):
    # https://monitor.hpcv-performanc.src.surf-hosted.nl/reframe-api/tests/CUDA/CUFFT/_timeseries

    min_timestamp = get_request_argument('min_timestamp', TIMESTAMP_REGEXP)
    max_timestamp = get_request_argument('max_timestamp', TIMESTAMP_REGEXP)
    # Ignored atm
    study = get_request_argument('study', STUDY_REGEXP)
    if not study:
        study = "default"
    group = validate_request_argument('group', group, GROUP_REGEXP)
    test = validate_request_argument('test', test, TEST_REGEXP)
    if not group:
        group = "default"

    if ES_API_VERSION == "eessi":
        q = {
            "wildcard": {
                "short_test_name.enum": { "value": group+"_"+test }
            }
        }
    else:
        q = {
            "bool": {
                "filter": [
                    {"term": {"study.keyword": study}},
                    {"term": {"name.keyword": group}},
                    {"term": {"subname.keyword": test}}]
            }
        }

    q = add_timestamp_to_query(min_timestamp, max_timestamp, q)
    # return jsonify(q)
    timeseries = []
    search_after = None

    while True:

        r = client.search(index=ES_INDEX,
            query=q,
            sort=[
                {"timestamp": "asc"}
            ],
            size=10000,
            search_after=search_after,
            _source=True,
        ).body

        hits = r['hits']['hits']

        for hit in hits:
            source = hit['_source']
            if source['perfvars'] is not None:
                source['performance_variables'] = source['perfvars']
            else:
                source['performance_variables'] = []
            del source['perfvars']
            source['id'] = hit['_id']
            #source['test_parameters'] = []
            source.setdefault('software_stack', 'production')
            source.setdefault('is_production_software_stack', True)
            source.setdefault('environment', 'default')
            source.setdefault('study', study)
            source['timestamp'] = source['timestamp'][:-1]  # Strip off Z at the end
            timeseries.append(source)

        if len(hits) < 10000 or (len(hits) >= 1 and 'sort' not in hits[-1]):
            break

        search_after = hits[-1]['sort']

    res = dict(
        name=group, subname=test,
        timeseries=timeseries
        )

    return jsonify(res)


@app.route("/reframe-api/tests/latest", methods=['GET','OPTIONS'])
def latest_tests():

    if request.method == "OPTIONS":
        response = Flask.response_class()
        response.headers.add("Access-Control-Allow-Origin", "http://localhost:8080")
        response.headers.add("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        response.headers.add("Access-Control-Allow-Headers", "Content-Type, Authorization")
        return response, 204  # No content response for preflight

    query = {
        "bool": {
            "filter": {
                "exists": {
                    "field": "check_params"
                }
            }
        }
    }

    aggs = {
        'unique_systems':{
            "terms" : { "field" : "system.enum",  
                       "size" : 100000 },
        },
        'unique_modules':{
            "terms" : { "field" : "check_params.module_name.enum",
                         "size" : 100000 }
        },
        'unique_tests_combinations':{
            "terms": {
                "size": 100000,
                "script": "doc['system.enum'] + ' | ' + doc['check_params.module_name.enum']  + ' | ' + doc['check_params.device_type.enum'] + ' | ' +doc['check_params.scale.enum']"
            },
            "aggs":{
                "top_modules": {
                    "top_hits": {
                        "_source": {
                            "includes": [ "system", 
                                          "check_params.module_name", 
                                          "check_params.device_type", 
                                          "check_params.scale", 
                                          "timestamp", 
                                          "result", 
                                          "fail_phase",
                                          "fail_reason",  ]
                        },
                        "sort": [
                        {
                            "timestamp": {
                            "order": "desc"
                            }
                        }
                        ],
                        "size": 10
                    }
                }
            }
        },
    }

    r = client.search(index=ES_INDEX,
        query=query,
        aggs=aggs,
        size=0,
        _source=False,
    ).body

    hits = list(map(lambda b: b['top_modules']['hits']['hits'],r['aggregations']['unique_tests_combinations']['buckets']))

    res = jsonify(dict(
        unique_systems=list(map(lambda b: b['key'],r['aggregations']['unique_systems']['buckets'])), 
        unique_modules=list(map(lambda b: b['key'],r['aggregations']['unique_modules']['buckets'])),
        unique_module_tests=hits
    ))
    
    res.headers.add("Access-Control-Allow-Origin", "http://localhost:8080")
    res.headers.add("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
    res.headers.add("Access-Control-Allow-Headers", "Content-Type, Authorization")

    return res


@app.route("/reframe-api/tests/<group>/<test>/_software_stacks")
def test_software_stacks(group, test):
    # https://monitor.hpcv-performanc.src.surf-hosted.nl/reframe-api/tests/CUDA/CUFFT/_software_stacks
    # Ignored atm
    if ES_API_VERSION == "eessi":
        return dict(software_stacks=["production"])

    min_timestamp = get_request_argument('min_timestamp', TIMESTAMP_REGEXP)
    max_timestamp = get_request_argument('max_timestamp', TIMESTAMP_REGEXP)
    study = get_request_argument('study', STUDY_REGEXP)
    group = validate_request_argument('group', group, GROUP_REGEXP)
    test = validate_request_argument('test', test, TEST_REGEXP)
    if not study:
        study = "default"
    q = {
        "bool": {
            "filter": [
                {"term": {"study.keyword": study}},
                {"term": {"name.keyword": group}},
                {"term": {"subname.keyword": test}}]
        }
    }
    q = add_timestamp_to_query(min_timestamp, max_timestamp, q)
    r = client.search(index=ES_INDEX, 
       query=q,
       aggs={
           "parameters": {
               "terms": {
                   "field": "software_stack.keyword"
               }
           }
       },
       _source=False,
    ).body

    return {"software_stacks": r["aggregations"]["parameters"]["buckets"]}
