#!/usr/bin/env python
import os, json
from elasticsearch import Elasticsearch
from flask import Flask, jsonify, request

print(os.environ['ES_API_KEY'])

client = Elasticsearch('https://145.38.194.99:80/', 
    api_key=os.environ['ES_API_KEY'],
    verify_certs=False)

app = Flask(__name__)

@app.route("/reframe-api/_studies")
def studies():
    return jsonify(dict(studies=[dict(name='default')]))

@app.route("/reframe-api/tests")
def groups():
    #study = request.args.get('study')

    r = client.search(index='eessi', 
       aggs={
           "group_counts": {
             "terms": {
               "field": "short_test_name.enum"
             }
           }
       },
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

@app.route("/reframe-api/tests/<group>")
def tests_in_a_group(group):

    r = client.search(index='eessi', 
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
                }
             }
           }
       },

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

@app.route("/reframe-api/tests/<group>/<test>/_params")
def test_params(group, test):
    # https://monitor.hpcv-performanc.src.surf-hosted.nl/reframe-api/tests/CUDA/CUFFT/_params

    # XXX might need nested datatype for this type of query
    """
    r = client.search(index='eessi', 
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
    r = client.search(index='eessi', 
       query={
             "wildcard": {
               "short_test_name.enum": {
                 "value": group+"_"+test
               }
             }
       })

    occurring_parameters = set()
    occurring_parameter_values = {}
    for hit in r['hits']['hits']:
        source = hit['_source']
        for tp in source['test_parameters']:
            name = tp['name']
            value = tp['value']
            occurring_parameters.add(name)
            if name not in occurring_parameter_values:
                occurring_parameter_values[name] = set([value])
            else:
                occurring_parameter_values[name].add(value)

    
    parameter_config = []
    for pname in occurring_parameters:
        for pvalue in occurring_parameter_values[pname]:
            parameter_config.append({'tp_'+pname: pvalue})

    parameter_types = {pname: 'str' for pname in occurring_parameters}

    res = dict(
        parameter_config=parameter_config,
        parameter_types=parameter_types
    )
    return jsonify(res)

@app.route("/reframe-api/tests/<group>/<test>/_timeseries")
def test_timeseries(group, test):
    # https://monitor.hpcv-performanc.src.surf-hosted.nl/reframe-api/tests/CUDA/CUFFT/_timeseries

    r = client.search(index='eessi', 
        query={
            "wildcard": {
              "short_test_name.enum": {
                "value": group+"_"+test
              }
            }
        },
        sort=[
            {"timestamp": "asc"}
        ],
        size=10000,
       _source=True,
    ).body

    # XXX sort by timestamp
    hits = r['hits']['hits']

    timeseries = []
    for hit in hits:
        source = hit['_source']
        if source['perfvars'] is None:
            continue
        source['id'] = hit['_id']
        source['performance_variables'] = source['perfvars']
        del source['perfvars']
        #source['test_parameters'] = []
        source['software_stack'] = 'production'
        source['is_production_software_stack'] = True
        source['environment'] = 'default'
        source['timestamp'] = source['timestamp'][:-1]  # Strip off Z at the end
        timeseries.append(source)

    res = dict(
        name=group, subname=test,
        timeseries=timeseries
        )

    return jsonify(res)


@app.route("/reframe-api/tests/<group>/<test>/_software_stacks")
def test_software_stacks(group, test):
    # https://monitor.hpcv-performanc.src.surf-hosted.nl/reframe-api/tests/CUDA/CUFFT/_software_stacks
    return dict(software_stacks=["production"])


"""
r = client.search(index='eessi', query={
   "wildcard": {
     "name.enum": {
        "value": "*Py*"
     }
  }
}).body

print(json.dumps(r))
"""