"""Actual Turtle/JSON-LD strings share RDF 1.1 SHACL enumeration semantics."""
import json
from pathlib import Path
import tempfile
import unittest
from checkers.instances import check_instances

ROOT=Path(__file__).resolve().parents[4]
CORE=ROOT/'ontology/schema/tdoc-ontology.ttl'
SHAPES=CORE.with_name('tdoc-ontology-shapes.ttl')
T='https://w3id.org/spectra#'


class StringLiteralContracts(unittest.TestCase):
    def test_actual_jsonld_and_turtle_typed_strings_have_identical_enum_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)
            turtle=path/'typed.ttl';turtle.write_text('''@prefix t: <https://w3id.org/spectra#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
<urn:cap> a t:CapabilityItem ; t:specNumber "38.306"^^xsd:string ;
 t:capabilityGranularity "Per-UE"^^xsd:string ; t:granularity "section"^^xsd:string ; t:capabilityItemName "codebookParameters"^^xsd:string .''')
            jsonld=path/'typed.jsonld';jsonld.write_text(json.dumps({'@context':{'t':T,'xsd':'http://www.w3.org/2001/XMLSchema#'},'@id':'urn:cap','@type':'t:CapabilityItem',**{'t:'+key:{'@value':value,'@type':'xsd:string'} for key,value in [('specNumber','38.306'),('capabilityGranularity','Per-UE'),('granularity','section'),('capabilityItemName','codebookParameters')]}}))
            for data in [turtle,jsonld]:
                result=check_instances(data,CORE,SHAPES,required_classes=(T+'CapabilityItem',))
                self.assertTrue(result.passed,result.issues)
                self.assertGreater(result.focus_nodes,0)
            invalid=path/'invalid.ttl';invalid.write_text(turtle.read_text().replace('Per-UE','invented'))
            self.assertFalse(check_instances(invalid,CORE,SHAPES).passed)


if __name__=='__main__':unittest.main()
