#!/usr/bin/env python
import os, json, re
from flask import Flask, jsonify, request
from werkzeug.exceptions import BadRequest
import logging

ES_API_KEY = os.environ['ES_API_KEY']
ES_VERIFY_CERTS = os.environ.get('ES_VERIFY_CERTS', '') == 'YES'
ES_URL = os.environ.get('ES_URL', 'https://145.38.194.99:80/')
ES_INDEX = os.environ.get('ES_INDEX', 'eessi')
ES_API_VERSION = os.environ.get('ES_API_VERSION', 'eessi')
PROXY_PREFIX = os.environ.get('PROXY_PREFIX', '/')              # E.g. "/" or "/reframe-api/"
GIT_LINK_BASE = os.environ.get('GIT_LINK_BASE', None)
SRC_ROOT = os.environ.get('SRC_ROOT', None)

if PROXY_PREFIX[-1] != '/':
    PROXY_PREFIX += '/'

# Argh, EESSI ES instance seems to be v8, while SURF one is v9.
# And the different versions need different Python client modules
if ES_API_VERSION == 'eessi':
    from elasticsearch8 import Elasticsearch
else:
    # Assumes version is compatible with SURF instance (currently v9)
    assert ES_API_VERSION == 'surf'
    from elasticsearch import Elasticsearch

DUMP_MAPPING_AND_SETTINGS = False
DUMP_CLIENT_COMMUNICATION = False

STUDY_REGEXP = r'[A-Za-z0-9\.\-_]+'
GROUP_REGEXP = r'[A-Za-z0-9_-]+'
TEST_REGEXP = r'[A-Za-z0-9_-]+'
TIMESTAMP_REGEXP = r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z'

def normalize_source_file(src):
    if SRC_ROOT is None:
        return src
    splitted = src.split(os.sep)
    if SRC_ROOT in splitted:
        idx = splitted.index(SRC_ROOT)
        splitted = splitted[idx:]
    return os.sep.join(splitted)

def get_request_argument(name, regexp):
    value = request.args.get(name)
    if value is None:
        return value
    m = re.match(regexp, value)
    if m is None:
        raise BadRequest("Value '%s' for parameter %s does not adhere to regexp '%s'" % (value, name, regexp))
    return m.group(0)

def validate_request_argument(name, value, regexp):
    if value is None:
        return value
    m = re.match(regexp, value)
    if m is None:
        raise BadRequest("Value '%s' for parameter %s does not adhere to regexp '%s'" % (value, name, regexp))
    return m.group(0)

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
            return 'mixed'
        elif float_match:
            return 'float'  # int and float values -> float
        else:
            return 'int'
    else:
        if float_match:
            if str_match:
                return 'mixed'
            else:
                return 'float'
        else:
            return 'str'

def add_timestamp_to_query(q, min_timestamp, max_timestamp):
    ts = {}
    if min_timestamp is not None:
        ts['gte'] = min_timestamp
    if max_timestamp is not None:
        ts['lte'] = max_timestamp

    if len(ts) > 0:
        if 'bool' in q:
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


if DUMP_CLIENT_COMMUNICATION:
    logging.basicConfig(level=logging.DEBUG)
    logging.getLogger("elastic_transport").setLevel(logging.DEBUG)
    logging.getLogger("elastic_transport.transport").setLevel(logging.DEBUG)

# Get the party started...
print('Connecting to %s, verify_certs is %s, index is %s' % (ES_URL, ES_VERIFY_CERTS, ES_INDEX))

# Connect to the query engine
client = Elasticsearch(
    ES_URL,
    api_key=ES_API_KEY,
    verify_certs=ES_VERIFY_CERTS)

if DUMP_MAPPING_AND_SETTINGS:
    print(client.info())
    mapping = client.indices.get_mapping(index=ES_INDEX).body
    settings = client.indices.get_settings(index=ES_INDEX).body
    json.dump(mapping, open('mapping.'+ES_API_VERSION+'.json','wt'))
    json.dump(settings, open('settings.'+ES_API_VERSION+'.json','wt'))

# The app itself

app = Flask(__name__)

@app.route(PROXY_PREFIX+'_studies')
def studies():
    resp = client.search(
        index=ES_INDEX,
        aggs={
            'unique_values': {
                'terms': {'field': 'study.keyword', 'size': 1000}
            }
        },
        size=0)

    studies = [bucket['key'] for bucket in resp['aggregations']['unique_values']['buckets']]

    lst = []
    for s in studies:
        lst.append(dict(name=s, user='unknown', startdate=''))

    res = dict(studies=lst)

    return jsonify(res)


@app.route(PROXY_PREFIX+'tests')
def groups():
    # Optional
    study = get_request_argument('study', STUDY_REGEXP)

    query = None
    aggs = None

    if ES_API_VERSION == 'surf':

        query = {
             'bool': {
                 'must_not': [
                     {'term': {'marked_faulty': True}}
                 ]
             }
         }

        if study is not None:
            query['bool']['filter'] = [
                {'term': {'study.keyword': study}},
            ]

        aggs = {
            'group_counts': {
                'terms': {'field': 'name.keyword', 'size': 1000}
            }
        }

    elif ES_API_VERSION == 'eessi':

        aggs = {
            'group_counts': {
                'terms': {'field': 'short_test_name.enum', 'size': 100}
            }
        }

    r = client.search(
        index=ES_INDEX,
        query=query,
        aggs=aggs,
        size=10000,
        _source=False
        ).body

    total_count = 0
    for bucket in r['aggregations']['group_counts']['buckets']:
        total_count += bucket['doc_count']

    if ES_API_VERSION == 'eessi':
        tests = [ dict(key='EESSI', name='EESSI', doc_count=total_count) ]
    else:
        tests = r['aggregations']['group_counts']['buckets']

    tests.sort(key=lambda e: e['key'])

    res = dict(
        # XXX change the API spec to name this field "groups"
        tests=dict(tests=tests)
    )

    if study is not None:
        res['study'] = study

    return jsonify(res)
    

@app.route(PROXY_PREFIX+'tests/<group>')
def tests_in_a_group(group):
    group = validate_request_argument('group', group, GROUP_REGEXP)
    # Optional
    study = get_request_argument('study', STUDY_REGEXP)

    if ES_API_VERSION == 'eessi':
        r = client.search(
            index=ES_INDEX,
            query={
                'wildcard': {
                    'short_test_name.enum': {
                        'value': group+'_*'
                    }
                }
            },
            aggs={
                'test_counts': {
                    'terms': {
                        'script': {
                            # short_test_name == '<group>_....'
                            'inline': "doc['short_test_name.enum'].getValue().substring(%d)" % (len(group)+1)
                        },
                        'size': 100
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

    else:
        query = {
            'bool': {
                'filter': [
                    {'term': {'name.keyword': group}},
                ],
                'must_not': [
                    {'term': {'marked_faulty': True}}
                ]
            }
        }

        if study is not None:
            query['bool']['filter'].append({'term': {'study.keyword': study}})

        resp = client.search(
            index=ES_INDEX,
            size=0,
            query=query,
            aggs={
                'group_counts': {
                    'terms': {'field': 'subname.keyword', 'size': 1000}
                }
            }
        )

        tests = resp['aggregations']['group_counts']['buckets']

    tests.sort(key=lambda e: e['key'])

    return jsonify({
        'tests': {
            'size': len(tests),
            'tests': tests
        }
    })


@app.route(PROXY_PREFIX+'tests/<group>/<test>/_params')
def test_params(group, test):

    group = validate_request_argument('group', group, GROUP_REGEXP)
    test = validate_request_argument('test', test, TEST_REGEXP)
    # Optional
    study = get_request_argument('study', STUDY_REGEXP)
    min_timestamp = get_request_argument('min_timestamp', TIMESTAMP_REGEXP)
    max_timestamp = get_request_argument('max_timestamp', TIMESTAMP_REGEXP)

    # XXX might need nested datatype for this type of query
    '''
    r = client.search(index=ES_INDEX, 
       query={
             'wildcard': {
               'short_test_name.enum': {
                 'value': group+'_'+test
               }
             }
       },

       aggs={
         'parameters': {
            'terms': {
              'field': 'test_parameters.name.enum'
            },
            'aggs': {
              'value_counts': {
                  'terms': {
                      'field': 'test_parameters.value.enum'
                  }
              }
            }
         }
       },

       _source=False,
    ).body
    '''

    # XXX for now retrieve full documents and process them...
    # todo: merge el versions
    if ES_API_VERSION == 'eessi':
        q = {
            'wildcard': {
                'short_test_name.enum': { 'value': group+'_'+test }
            }
        }
    else:
        q = {
            'bool': {
                'filter': [
                    {'term': {'name.keyword': group}},
                    {'term': {'subname.keyword': test}}
                ]
            }
        }

        if study is not None:
            q['bool']['filter'].append({'term': {'study.keyword': study}})

    q = add_timestamp_to_query(q, min_timestamp, max_timestamp)
    # print('QUERY:', q)
    # return jsonify({'q': q})
    occurring_parameters = set()
    occurring_parameter_values = {}
    occurring_parameter_counts = {}
    total_count = 0

    search_after = None

    while True:
        # XXX todo: check if this aggregation can be implemented server side
        r = client.search(
            index=ES_INDEX,
            query=q,
            size=10000,
            search_after=search_after,
            _source=['test_parameters'])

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


@app.route(PROXY_PREFIX+'tests/<group>/<test>/_software_stacks')
def test_software_stacks(group, test):
    if ES_API_VERSION == 'eessi':
        # Ignored atm, EESSI doesn't have the concept of software stacks
        return dict(software_stacks=['production'])

    group = validate_request_argument('group', group, GROUP_REGEXP)
    test = validate_request_argument('test', test, TEST_REGEXP)
    # Optional
    study = get_request_argument('study', STUDY_REGEXP)
    min_timestamp = get_request_argument('min_timestamp', TIMESTAMP_REGEXP)
    max_timestamp = get_request_argument('max_timestamp', TIMESTAMP_REGEXP)

    q = {
        'bool': {
            'filter': [
                {'term': {'name.keyword': group}},
                {'term': {'subname.keyword': test}}
            ]
        }
    }

    if study is not None:
        q['bool']['filter'].append({'term': {'study.keyword': study}})

    q = add_timestamp_to_query(q, min_timestamp, max_timestamp)

    r = client.search(index=ES_INDEX,
       query=q,
       aggs={
           'parameters': {
               'terms': {
                   'field': 'software_stack.keyword'
               }
           }
       },
       _source=False,
    ).body

    software_stacks = [ e['key'] for e in r['aggregations']['parameters']['buckets'] ]
    software_stacks.sort()

    return {'software_stacks': software_stacks}


@app.route(PROXY_PREFIX+'tests/<group>/<test>/_timeseries')
def test_timeseries(group, test):

    group = validate_request_argument('group', group, GROUP_REGEXP)
    test = validate_request_argument('test', test, TEST_REGEXP)
    # Optional
    study = get_request_argument('study', STUDY_REGEXP)
    min_timestamp = get_request_argument('min_timestamp', TIMESTAMP_REGEXP)
    max_timestamp = get_request_argument('max_timestamp', TIMESTAMP_REGEXP)

    if ES_API_VERSION == 'eessi':
        q = {
            'wildcard': {
                'short_test_name.enum': { 'value': group+'_'+test }
            }
        }
    else:
        q = {
            'bool': {
                'filter': [
                    {'term': {'name.keyword': group}},
                    {'term': {'subname.keyword': test}}
                ]
            }
        }

        if study is not None:
            q['bool']['filter'].append({'term': {'study.keyword': study}})

    q = add_timestamp_to_query(q, min_timestamp, max_timestamp)

    # Since ElasticSearch has a hard limit of how many results will be returned, we need
    # to loop successive queries until we have all results

    timeseries = []
    search_after = None

    while True:

        r = client.search(index=ES_INDEX,
            query=q,
            sort=[
                {'timestamp': 'asc'}
            ],
            size=10000,
            search_after=search_after,
            _source=True,
        ).body

        hits = r['hits']['hits']

        for hit in hits:
            source = hit['_source']
            #print(source)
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
            source.setdefault('study', 'default')

            source['timestamp'] = source['timestamp'][:-1]  # Strip off Z at the end

            if 'filename' in source and source['filename'] != None and source['filename'] != '':
                source_filename = normalize_source_file(source['filename'])
                if 'suite_commit' in source:
                    test_suite_commit = source['suite_commit']
                    if test_suite_commit is not None:
                        # https://git.ia.surf.nl/reframe/reframe-surf/-/blob/b583f4d54680999b8f65a83bf344572b7e2e8bd6/production_tests/applications/blender/blender.py
                        source['git_link'] = GIT_LINK_BASE + '/' + test_suite_commit + '/' + source_filename
                elif 'suite_version' in source:
                    test_suite_version = source['suite_version']
                    if test_suite_version is not None:
                        # https://git.ia.surf.nl/reframe/reframe-surf/-/blob/1.24.10/production_tests/applications/blender/blender.py?ref_type=tags
                        source['git_link'] = GIT_LINK_BASE + '/' + test_suite_version + '/' + source_filename
                elif 'suite_branch' in source:
                    test_suite_branch = source['suite_branch']
                    if test_suite_branch is not None:
                        # https://git.ia.surf.nl/reframe/reframe-surf/-/blob/main/production_tests/applications/blender/blender.py
                        source['git_link'] = GIT_LINK_BASE + '/' + test_suite_branch + '/' + source_filename

            timeseries.append(source)

        if len(hits) < 10000 or (len(hits) >= 1 and 'sort' not in hits[-1]):
            break

        search_after = hits[-1]['sort']

    res = dict(
        name=group,
        subname=test,
        timeseries=timeseries
    )

    return jsonify(res)


@app.route(PROXY_PREFIX+'tests/latest', methods=['GET','OPTIONS'])
def latest_tests():

    if request.method == 'OPTIONS':
        response = Flask.response_class()
        response.headers.add('Access-Control-Allow-Origin', 'http://localhost:8080')
        response.headers.add('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        response.headers.add('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        return response, 204  # No content response for preflight

    query = {
        'bool': {
            'filter': {
                'exists': {
                    'field': 'check_params'
                }
            }
        }
    }

    aggs = {
        'unique_systems':{
            'terms' : { 'field' : 'system.enum',
                       'size' : 100000 },
        },
        'unique_modules':{
            'terms' : { 'field' : 'check_params.module_name.enum',
                         'size' : 100000 }
        },
        'unique_tests_combinations':{
            'terms': {
                'size': 100000,
                'script': "doc['system.enum'] + ' | ' + doc['check_params.module_name.enum']  + ' | ' + doc['check_params.device_type.enum'] + ' | ' +doc['check_params.scale.enum']"
            },
            'aggs':{
                'top_modules': {
                    'top_hits': {
                        '_source': {
                            'includes': [ 'system',
                                          'check_params.module_name',
                                          'check_params.device_type',
                                          'check_params.scale',
                                          'timestamp',
                                          'result',
                                          'fail_phase',
                                          'fail_reason' ]
                        },
                        'sort': [
                        {
                            'timestamp': {
                            'order': 'desc'
                            }
                        }
                        ],
                        'size': 10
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
    
    res.headers.add('Access-Control-Allow-Origin', 'http://localhost:8080')
    res.headers.add('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
    res.headers.add('Access-Control-Allow-Headers', 'Content-Type, Authorization')

    return res
