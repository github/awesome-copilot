"""Regression tests for scripts/alm_scan.py (run from the skill folder: python -m unittest discover -s tests)."""

import functools
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time
import unittest
import unittest.mock
import zipfile
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SKILL, "scripts"))
sys.dont_write_bytecode = True  # keep __pycache__ out of the skill folder that gets submitted

import alm_scan  # noqa: E402

GUID_A = "11111111-2222-3333-4444-555555555555"
GUID_CHILD = "99999999-8888-7777-6666-555555555555"
ENV_KEY_GUID = "a1b2c3d4-0000-4000-8000-123456789abc"


def write(root, rel, content):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content if isinstance(content, str) else json.dumps(content, indent=2))
    return path


def flow(connection_refs, actions, parameters=None):
    params = {"$connections": {"defaultValue": {}, "type": "Object"},
              "$authentication": {"defaultValue": {}, "type": "SecureObject"}}
    params.update(parameters or {})
    return {"properties": {"connectionReferences": connection_refs,
                           "definition": {"$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#",
                                          "contentVersion": "1.0.0.0", "parameters": params,
                                          "triggers": {"manual": {"type": "Request", "kind": "Button", "inputs": {}}},
                                          "actions": actions}},
            "schemaVersion": "1.0.0.0"}


def cr(api, logical=None, runtime="embedded"):
    if logical is None:
        return {"connectionName": "shared-{}-abc".format(api), "source": "Embedded", "id": "/providers/Microsoft.PowerApps/apis/" + api}
    return {"api": {"name": api}, "connection": {"connectionReferenceLogicalName": logical}, "runtimeSource": runtime}


def dv_action(op, params, conn="shared_commondataserviceforapps"):
    return {"type": "OpenApiConnection", "inputs": {"host": {"connectionName": conn, "operationId": op,
                                                             "apiId": "/providers/Microsoft.PowerApps/apis/" + conn},
                                                    "parameters": params}}


def build_bad_xml_repo(root):
    os.makedirs(os.path.join(root, ".git"))
    src = "solution/src"
    write(root, src + "/Other/Solution.xml", """<?xml version="1.0" encoding="utf-8"?>
<ImportExportXml version="9.2.24012.196" SolutionPackageVersion="9.2" languagecode="1033" generatedBy="CrmLive">
  <SolutionManifest>
    <UniqueName>BadSolution</UniqueName>
    <LocalizedNames><LocalizedName description="Copy of Bad Solution" languagecode="1033" /></LocalizedNames>
    <Version>1.0.0.0</Version>
    <Managed>0</Managed>
    <Publisher><UniqueName>DefaultPublisherorg123</UniqueName><CustomizationPrefix>new</CustomizationPrefix>
      <CustomizationOptionValuePrefix>10000</CustomizationOptionValuePrefix></Publisher>
    <RootComponents>
      <RootComponent type="1" schemaName="account" behavior="0" />
      <RootComponent type="1" schemaName="new_appconfig" behavior="0" />
      <RootComponent type="1" schemaName="abc_othertable" behavior="1" />
    </RootComponents>
    <MissingDependencies>
      <MissingDependency>
        <Required type="1" schemaName="cr9_lookuptable" displayName="Lookup Table" solution="Active" />
        <Dependent type="2" schemaName="new_lookupid" displayName="Lookup" />
      </MissingDependency>
      <MissingDependency>
        <Required type="1" schemaName="vend_thing" displayName="Vendor thing" solution="VendorBase (2.0.0.0)" />
        <Dependent type="2" schemaName="new_thingid" displayName="Thing" />
      </MissingDependency>
    </MissingDependencies>
  </SolutionManifest>
</ImportExportXml>""")
    write(root, src + "/Other/Customizations.xml", """<?xml version="1.0" encoding="utf-8"?>
<ImportExportXml><Entities /><Roles /><Workflows />
  <connectionreferences>
    <connectionreference connectionreferencelogicalname="new_sharedcommondataserviceforapps_abc12">
      <connectionreferencedisplayname>Dataverse</connectionreferencedisplayname>
      <connectorid>/providers/Microsoft.PowerApps/apis/shared_commondataserviceforapps</connectorid>
    </connectionreference>
    <connectionreference connectionreferencelogicalname="new_sharedoffice365_unused">
      <connectionreferencedisplayname>Outlook</connectionreferencedisplayname>
      <connectorid>/providers/Microsoft.PowerApps/apis/shared_office365</connectorid>
    </connectionreference>
  </connectionreferences>
</ImportExportXml>""")
    ev = src + "/environmentvariabledefinitions/"
    write(root, ev + "new_SiteUrl/environmentvariabledefinition.xml", """<environmentvariabledefinition schemaname="new_SiteUrl">
  <defaultvalue>https://contoso-dev.sharepoint.com/sites/dev</defaultvalue><type>100000000</type><isrequired>0</isrequired></environmentvariabledefinition>""")
    write(root, ev + "new_SiteUrl/environmentvariablevalues.json",
          {"environmentvariablevalues": {"environmentvariablevalue": {"@schemaname": "new_SiteUrl", "value": "https://contoso-dev.sharepoint.com/sites/dev"}}})
    write(root, ev + "new_ApiKey/environmentvariabledefinition.xml", """<environmentvariabledefinition schemaname="new_ApiKey">
  <defaultvalue>SuperSecretValue123</defaultvalue><type>100000005</type></environmentvariabledefinition>""")
    write(root, ev + "new_Config/environmentvariabledefinition.xml", """<environmentvariabledefinition schemaname="new_Config">
  <defaultvalue>{not json</defaultvalue><type>100000003</type></environmentvariabledefinition>""")
    write(root, ev + "new_Required/environmentvariabledefinition.xml", """<environmentvariabledefinition schemaname="new_Required">
  <type>100000000</type><isrequired>1</isrequired></environmentvariabledefinition>""")
    write(root, ev + "abc_Foreign/environmentvariabledefinition.xml", """<environmentvariabledefinition schemaname="abc_Foreign">
  <defaultvalue>ok</defaultvalue><type>100000000</type></environmentvariabledefinition>""")
    actions = {
        "Get_row": dv_action("GetItem", {"entityName": "accounts", "recordId": GUID_A}),
        "Update_owner": dv_action("UpdateRecord", {"entityName": "incidents", "item/ownerid@odata.bind": "/teams(" + GUID_A + ")"}),
        "List_other_env": dv_action("ListRecordsWithOrganization", {"organization": "https://contoso-dev.crm.dynamics.com", "entityName": "accounts"}),
        "Legacy": dv_action("GetItems", {"dataset": "contoso.crm.dynamics.com"}, conn="shared_commondataservice"),
        "Call_http": {"type": "Http", "inputs": {"method": "POST",
                                                 "uri": "https://prod-12.westus.logic.azure.com/workflows/abc/triggers/manual/paths/invoke?api-version=2016-06-01&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"}},
        "Call_api": {"type": "Http", "inputs": {"method": "GET", "uri": "https://api-uat.contoso.com/orders"}},
        "Call_func": {"type": "Http", "inputs": {"method": "GET", "uri": "https://contoso-orders.azurewebsites.net/api/run"}},
        "Local": {"type": "Http", "inputs": {"method": "GET", "uri": "http://localhost:7071/api/test"}},
        "Send": dv_action("SendEmailV2", {"emailMessage/To": "ops.team@contoso-corp.com"}, conn="shared_office365"),
        "Check_env": {"type": "If", "expression": {"equals": ["@variables('env')", "Prod"]},
                      "actions": {"Compose": {"type": "Compose", "inputs": "@{if(equals(variables('env'),'prod'),'a','b')}"}}},
        "Child": {"type": "Workflow", "inputs": {"host": {"workflowReferenceName": GUID_CHILD}}},
        "Env_name": {"type": "Compose", "inputs": "@{workflow()['tags']['environmentName']}"},
        "Post_teams": dv_action("PostMessageToConversation", {"body/recipient/groupId": GUID_A, "poster": "Flow bot"}, conn="shared_teams"),
        "Ai": dv_action("aibuilderpredict_textrecognition", {"recordId": GUID_A}),
        "Get_items": dv_action("GetItems", {"dataset": "https://contoso.sharepoint.com/sites/HR", "table": GUID_A},
                               conn="shared_sharepointonline"),
    }
    write(root, src + "/Workflows/BadFlow-" + GUID_A.upper() + ".json",
          flow({"shared_commondataserviceforapps": cr("shared_commondataserviceforapps", "new_sharedcommondataserviceforapps_abc12"),
                "shared_office365": cr("shared_office365"),
                "shared_teams": cr("shared_teams", "new_sharedteams_missing", runtime="invoker"),
                "shared_commondataservice": cr("shared_commondataservice", "new_sharedcommondataserviceforapps_abc12")},
               actions,
               {"Site (new_SiteUrl)": {"defaultValue": "https://contoso-dev.sharepoint.com/sites/dev", "type": "String",
                                       "metadata": {"schemaName": "new_SiteUrl"}},
                "Ghost (new_Ghost)": {"defaultValue": "", "type": "String", "metadata": {"schemaName": "new_Ghost"}}}))
    write(root, src + "/Workflows/BadFlow-" + GUID_A.upper() + ".json.data.xml",
          '<Workflow WorkflowId="{' + GUID_A + '}" Name="Test - Bad Flow"><StateCode>0</StateCode><Category>5</Category></Workflow>')
    write(root, src + "/WebResources/new_/scripts/form.js",
          'var url = "https://contoso-dev.crm.dynamics.com/api/data/v9.2/";\nif (envName === "prod") { doThing(); }\n'
          'var key = { "client_secret": "s3cr3tV@lueXYZ12" };\n')
    write(root, src + "/Workflows/Classic-" + GUID_CHILD.upper() + ".xaml",
          '<Activity><InArgument>[New Microsoft.Xrm.Sdk.EntityReference("queue", New System.Guid("' + GUID_A + '"))]</InArgument></Activity>')
    write(root, src + "/Connectors/new_myapi_openapidefinition.json", {"swagger": "2.0", "host": "myapi-dev.contoso.com", "info": {"title": "My API"}})
    write(root, src + "/Other/Relationships.xml", "<EntityRelationships />")
    write(root, ".github/workflows/deploy.yml", """name: deploy
on: [push]
jobs:
  deploy:
    runs-on: windows-latest
    steps:
      - uses: microsoft/powerplatform-actions/pack-solution@v0
        with:
          solution-folder: solution/src
          solution-file: out/BadSolution.zip
          solution-type: Unmanaged
      - uses: microsoft/powerplatform-actions/import-solution@v1
        with:
          environment-url: https://contoso-test.crm.dynamics.com
          app-id: 00000000-0000-0000-0000-000000000000
          client-secret: Abc123SuperSecretLiteral
          tenant-id: ${{ secrets.TENANT }}
          solution-file: out/BadSolution.zip
          force-overwrite: true
          skip-dependency-check: true
          convert-to-managed: true
      - run: pac auth create --username admin@contoso.com --password Hunter2Literal
""")
    write(root, "settings/test.json", {"EnvironmentVariables": [{"SchemaName": "new_SiteUrl", "Value": "https://contoso.sharepoint.com/sites/test"}],
                                       "ConnectionReferences": [{"LogicalName": "new_sharedcommondataserviceforapps_abc12", "ConnectionId": "conn-shared-1",
                                                                 "ConnectorId": "/providers/Microsoft.PowerApps/apis/shared_commondataserviceforapps"}]})
    write(root, "settings/prod.json", {"EnvironmentVariables": [{"SchemaName": "new_SiteUrl", "Value": "https://contoso-dev.sharepoint.com/sites/dev"},
                                                                {"SchemaName": "new_ApiKey", "Value": "PlainTextSecret999"},
                                                                {"SchemaName": "new_Stale", "Value": "x"}],
                                       "ConnectionReferences": [{"LogicalName": "new_sharedcommondataserviceforapps_abc12", "ConnectionId": "conn-shared-1",
                                                                 "ConnectorId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"},
                                                                {"LogicalName": "new_sharedoffice365_unused", "ConnectionId": "",
                                                                 "ConnectorId": "/providers/Microsoft.PowerApps/apis/shared_office365"}]})
    with zipfile.ZipFile(os.path.join(root, "BadSolution_1_0_0_0.zip"), "w") as archive:
        archive.writestr("solution.xml", "<ImportExportXml><SolutionManifest><UniqueName>BadSolution</UniqueName>"
                                         "</SolutionManifest></ImportExportXml>")
        archive.writestr("customizations.xml", "<ImportExportXml/>")


def build_clean_yaml_repo(root):
    os.makedirs(os.path.join(root, ".git"))
    write(root, "solutions/ContosoCore/solution.yml", """ImportExportXml:
  '@version': 9.2.26085.166
  '@SolutionPackageVersion': 9.2
  SolutionManifest:
    UniqueName: ContosoCore
    LocalizedNames:
      LocalizedName:
        '@description': Contoso Core
        '@languagecode': 1033
    Descriptions:
    Version: 2.3.1.7
    Managed: 2
    Publisher:
      UniqueName: contoso
""")
    write(root, "solutions/ContosoCore/rootcomponents.yml", """RootComponents:
  RootComponent:
  - '@type': 1
    '@schemaName': cts_order
    '@behavior': 0
  - '@type': 1
    '@schemaName': account
    '@behavior': 2
""")
    write(root, "solutions/ContosoCore/missingdependencies.yml", "MissingDependencies: \n")
    write(root, "solutions/ContosoCore/solutioncomponents.yml", """SolutionComponents:
  Component:
  - '@path': /publishers/contoso
  - '@path': /connectionreferences/cts_sharepoint
  - '@path': /environmentvariabledefinitions/cts_SiteUrl
  - '@path': /environmentvariabledefinitions/cts_ListId
  - '@path': /modernflows/""" + GUID_A + """
  - '@path': /modernflows/""" + GUID_CHILD + """
""")
    write(root, "publishers/contoso/publisher.yml", """Publisher:
  UniqueName: contoso
  LocalizedNames:
    LocalizedName:
      '@description': Contoso
      '@languagecode': 1033
  EMailAddress: alm@contoso-corp.com
  CustomizationPrefix: cts
  CustomizationOptionValuePrefix: 41234
""")
    write(root, "connectionreferences/cts_sharepoint/connectionreference.yml", """connectionreference:
  '@connectionreferencelogicalname': cts_sharepoint
  connectionreferencedisplayname: SharePoint (service account)
  connectorid: /providers/Microsoft.PowerApps/apis/shared_sharepointonline
  iscustomizable: 1
""")
    for schema in ("cts_SiteUrl", "cts_ListId"):
        write(root, "environmentvariabledefinitions/{0}/environmentvariabledefinition.xml".format(schema),
              '<environmentvariabledefinition schemaname="{0}"><type>100000004</type><isrequired>1</isrequired>'
              '<displayname default="{0}" /></environmentvariabledefinition>'.format(schema))
    actions = {"Get_items": {"type": "OpenApiConnection", "inputs": {
        "host": {"connectionName": "shared_sharepointonline", "operationId": "GetItems",
                 "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"},
        "parameters": {"dataset": "@parameters('Site (cts_SiteUrl)')", "table": "@parameters('List (cts_ListId)')"}}},
        "Child": {"type": "Workflow", "inputs": {"host": {"workflowReferenceName": GUID_CHILD}}},
        "Link": {"type": "Compose", "inputs": "@{concat('Environment: ', workflow()?['tags']?['environmentName'])}"}}
    params = {"Site (cts_SiteUrl)": {"defaultValue": "https://contoso.sharepoint.com/sites/x", "type": "String", "metadata": {"schemaName": "cts_SiteUrl"}},
              "List (cts_ListId)": {"defaultValue": GUID_A, "type": "String", "metadata": {"schemaName": "cts_ListId"}}}
    write(root, "modernflows/{0}/SyncOrders-{1}.json".format(GUID_A, GUID_A.upper()),
          flow({"shared_sharepointonline": cr("shared_sharepointonline", "cts_sharepoint")}, actions, params))
    write(root, "modernflows/{0}/workflow.yml".format(GUID_A),
          "Workflow:\n  '@WorkflowId': '{" + GUID_A + "}'\n  '@Name': Sync orders\n  Category: 5\n  StateCode: 1\n")
    write(root, "modernflows/{0}/ChildFlow-{1}.json".format(GUID_CHILD, GUID_CHILD.upper()), flow({}, {}))
    write(root, "modernflows/{0}/workflow.yml".format(GUID_CHILD),
          "Workflow:\n  '@WorkflowId': '{" + GUID_CHILD + "}'\n  '@Name': Child flow\n  Category: 5\n  StateCode: 1\n")
    write(root, "data/cmt/data_schema.xml", "<entities />")
    for stage, conn in (("test", "conn-test-001"), ("prod", "conn-prod-001")):
        write(root, "deploy/settings/{}.json".format(stage), {
            "EnvironmentVariables": [{"SchemaName": "cts_SiteUrl", "Value": "https://contoso.sharepoint.com/sites/orders-" + stage},
                                     {"SchemaName": "cts_ListId", "Value": "#{ListId}#"}],
            "ConnectionReferences": [{"LogicalName": "cts_sharepoint", "ConnectionId": conn,
                                      "ConnectorId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"}]})
    write(root, ".github/workflows/release.yml", """name: release
on: workflow_dispatch
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: microsoft/powerplatform-actions/actions-install@v1
      - run: pac solution version --strategy gittags --patchversion 7
      - uses: microsoft/powerplatform-actions/pack-solution@v1
        with:
          solution-folder: .
          solution-file: out/ContosoCore_managed.zip
          solution-type: Managed
      - uses: microsoft/powerplatform-actions/check-solution@v1
        with:
          path: out/ContosoCore_managed.zip
  deploy-prod:
    needs: build
    environment: production
    runs-on: ubuntu-latest
    steps:
      - uses: microsoft/powerplatform-actions/import-solution@v1
        with:
          environment-url: ${{ vars.PROD_URL }}
          app-id: ${{ vars.APP_ID }}
          client-secret: ${{ secrets.CLIENT_SECRET }}
          tenant-id: ${{ vars.TENANT_ID }}
          solution-file: out/ContosoCore_managed.zip
          use-deployment-settings-file: true
          deployment-settings-file: deploy/settings/prod.json
          stage-and-upgrade: true
""")


class ScannerTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="alm-test-")
        cls.bad_root = os.path.join(cls.tmp, "bad")
        cls.clean_root = os.path.join(cls.tmp, "clean")
        build_bad_xml_repo(cls.bad_root)
        build_clean_yaml_repo(cls.clean_root)
        cls.bad = alm_scan.scan(cls.bad_root)
        cls.clean = alm_scan.scan(cls.clean_root)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def rules(self, result, severity=None):
        return {f["rule_id"] for f in result["findings"] if severity is None or f["severity"] == severity}

    def by_rule(self, result, rule_id):
        return [f for f in result["findings"] if f["rule_id"] == rule_id]


class BadRepoTests(ScannerTestCase):
    def test_solution_discovered(self):
        # The committed export of the same solution is reviewed too (it may differ from the source) and listed as a duplicate.
        self.assertEqual([s["name"] for s in self.bad["solutions"]], ["BadSolution", "BadSolution"])
        self.assertEqual([d["file"] for d in self.bad["duplicate_packages"]], ["BadSolution_1_0_0_0.zip"])
        inv = self.bad["solutions"][0]
        self.assertEqual(inv["format"], "xml")
        self.assertEqual(len(inv["connection_references"]), 2)
        self.assertEqual(len(inv["cloud_flows"]), 1)
        self.assertIn("shared_teams", inv["connectors_used"])

    def test_expected_rules_fire(self):
        expected = {"ENV-001", "ENV-002", "ENV-003", "ENV-004", "ENV-005", "ENV-007", "ENV-008",
                    "CR-001", "CR-002", "CR-003", "CR-004", "CR-006",
                    "DEP-001", "DEP-002", "DEP-004",
                    "LAY-001", "LAY-002", "LAY-005", "LAY-006",
                    "URL-001", "URL-002", "URL-004", "URL-005", "URL-006", "URL-007", "URL-009", "URL-010", "URL-011",
                    "STG-001", "STG-002", "STG-003", "STG-005", "STG-006",
                    "CFG-002", "CFG-003", "CFG-004", "CFG-005", "CFG-006",
                    "DPL-001", "DPL-002", "DPL-003", "DPL-004", "DPL-005", "DPL-006", "DPL-007", "DPL-008",
                    "DPL-009", "DPL-010", "DPL-011", "DPL-012", "DPL-013", "DPL-015", "SEC-001"}
        missing = expected - self.rules(self.bad)
        self.assertFalse(missing, "rules that did not fire: {}".format(sorted(missing)))

    def test_ai_builder_model_id_is_not_a_record_guid(self):
        evidence = [f["evidence"] for f in self.by_rule(self.bad, "URL-006")]
        self.assertTrue(any("recordId" in e for e in evidence))
        self.assertEqual(sum("recordId" in e for e in evidence), 1)

    def test_secrets_are_redacted(self):
        dump = json.dumps(self.bad)
        for secret in ("Abc123SuperSecretLiteral", "Hunter2Literal", "s3cr3tV@lueXYZ12", "PlainTextSecret999", "SuperSecretValue123",
                       "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"):
            self.assertNotIn(secret, dump)

    def test_dep_002_suppresses_duplicate_cr_002(self):
        self.assertEqual({f["evidence"] for f in self.by_rule(self.bad, "CR-002")}, {"new_sharedteams_missing"})

    def test_line_numbers_point_at_evidence(self):
        for finding in self.by_rule(self.bad, "URL-005") + self.by_rule(self.bad, "URL-006") + self.by_rule(self.bad, "URL-011"):
            path = os.path.join(self.bad_root, *finding["file"].split("/"))
            with open(path, encoding="utf-8") as handle:
                line = handle.read().splitlines()[finding["line"] - 1]
            token = finding["evidence"].split(" = ")[0].split("(")[0] if " = " in finding["evidence"] else finding["evidence"][:20]
            self.assertIn(token.strip('"'), line, finding)

    def test_flow_stage_branching_detected(self):
        flow_hits = [f for f in self.by_rule(self.bad, "STG-001") if f["file"].endswith(".json")]
        evidence = " ".join(f["evidence"] for f in flow_hits)
        self.assertIn("Prod", evidence)
        self.assertIn("'prod'", evidence)

    def test_summary_counts(self):
        summary = self.bad["summary"]
        self.assertGreater(summary["critical"], 0)
        self.assertGreater(summary["deployment_blockers"], 0)
        self.assertEqual(summary["critical"], sum(1 for f in self.bad["findings"] if f["severity"] == "Critical"))


class CleanRepoTests(ScannerTestCase):
    def test_no_critical_or_warning(self):
        noisy = [(f["rule_id"], f["file"], f["evidence"]) for f in self.clean["findings"] if f["severity"] != "Info"]
        self.assertEqual(noisy, [])

    def test_inventory(self):
        inv = self.clean["solutions"][0]
        self.assertEqual(inv["format"], "yaml")
        self.assertEqual(inv["publisher"]["prefix"], "cts")
        self.assertEqual(inv["package_type"], "Both (managed + unmanaged)")
        self.assertEqual(len(inv["deployment_settings_files"]), 2)
        flow_names = sorted(f["name"] for f in inv["cloud_flows"])
        self.assertEqual(flow_names, ["Child flow", "Sync orders"])
        self.assertEqual(inv["environment_variables"][0]["used_by"], ["flow 'Sync orders'"])


class ZipTests(unittest.TestCase):
    def make_zip(self, folder, name, unique):
        src = os.path.join(folder, "src-" + unique)
        write(src, "solution.xml", """<ImportExportXml><SolutionManifest><UniqueName>{0}</UniqueName><Version>1.2.0.0</Version>
<Managed>1</Managed><Publisher><UniqueName>contoso</UniqueName><CustomizationPrefix>cts</CustomizationPrefix></Publisher>
<RootComponents /><MissingDependencies /></SolutionManifest></ImportExportXml>""".format(unique))
        write(src, "customizations.xml", "<ImportExportXml />")
        write(src, "[Content_Types].xml", "<Types />")
        write(src, "Workflows/F-" + GUID_A.upper() + ".json", flow({"shared_office365": cr("shared_office365")}, {}))
        zip_path = os.path.join(folder, name)
        with zipfile.ZipFile(zip_path, "w") as archive:
            for base, _, files in os.walk(src):
                for file_name in files:
                    full = os.path.join(base, file_name)
                    archive.write(full, os.path.relpath(full, src))
        shutil.rmtree(src)
        return zip_path

    def test_folder_of_zips(self):
        tmp = tempfile.mkdtemp(prefix="alm-zips-")
        try:
            exports = os.path.join(tmp, "exports")
            os.makedirs(exports)
            self.make_zip(exports, "First_1_0.zip", "First")
            self.make_zip(exports, "Second_1_0.zip", "Second")
            out = os.path.join(tmp, "r.json")
            with redirect_stdout(io.StringIO()):
                code = alm_scan.main([exports, "--output", out])
            self.assertEqual(code, 0)
            with open(out, encoding="utf-8") as handle:
                result = json.load(handle)
            self.assertEqual(sorted(s["name"] for s in result["solutions"]), ["First", "Second"])
            files = sorted(f["file"] for f in result["findings"] if f["rule_id"] == "CR-001")
            self.assertEqual(len(files), 2)
            self.assertTrue(files[0].startswith("First_1_0.zip!") and files[1].startswith("Second_1_0.zip!"))
            self.assertEqual(result["summary"]["critical"], sum(1 for f in result["findings"] if f["severity"] == "Critical"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_invalid_or_oversized_zip_is_rejected_cleanly(self):
        tmp = tempfile.mkdtemp(prefix="alm-badzip-")
        try:
            corrupt = os.path.join(tmp, "Corrupt_1_0.zip")
            with open(corrupt, "w", encoding="utf-8") as handle:
                handle.write("not a zip")
            with self.assertRaises(SystemExit) as raised, redirect_stdout(io.StringIO()), \
                    unittest.mock.patch("sys.stderr", io.StringIO()) as stderr:
                alm_scan.main([corrupt])
            self.assertEqual(raised.exception.code, 2)
            self.assertIn("cannot open Corrupt_1_0.zip as a zip file", stderr.getvalue())

            big = self.make_zip(tmp, "Big_1_0.zip", "Big")
            with unittest.mock.patch.object(alm_scan, "MAX_ZIP_UNCOMPRESSED_BYTES", 10):
                with self.assertRaisesRegex(alm_scan.ScanError, "refusing to extract"):
                    alm_scan.scan(big)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_exported_zip(self):
        tmp = tempfile.mkdtemp(prefix="alm-zip-")
        try:
            src = os.path.join(tmp, "src")
            write(src, "solution.xml", """<ImportExportXml><SolutionManifest><UniqueName>Zipped</UniqueName><Version>1.2.0.0</Version>
<Managed>1</Managed><Publisher><UniqueName>contoso</UniqueName><CustomizationPrefix>cts</CustomizationPrefix></Publisher>
<RootComponents /><MissingDependencies /></SolutionManifest></ImportExportXml>""")
            write(src, "customizations.xml", "<ImportExportXml />")
            write(src, "[Content_Types].xml", "<Types />")
            write(src, "Workflows/F-" + GUID_A.upper() + ".json",
                  flow({"shared_office365": cr("shared_office365")}, {}))
            zip_path = os.path.join(tmp, "Zipped_managed.zip")
            with zipfile.ZipFile(zip_path, "w") as archive:
                for base, _, files in os.walk(src):
                    for name in files:
                        full = os.path.join(base, name)
                        archive.write(full, os.path.relpath(full, src))
            result = alm_scan.scan_zip(zip_path)
            self.assertEqual(result["solutions"][0]["name"], "Zipped")
            cr001 = [f for f in result["findings"] if f["rule_id"] == "CR-001"]
            self.assertEqual(len(cr001), 1)
            self.assertTrue(cr001[0]["file"].startswith("Zipped_managed.zip!"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_exported_canvas_app_and_repo_root_settings(self):
        tmp = tempfile.mkdtemp(prefix="alm-zipcanvas-")
        try:
            repo = os.path.join(tmp, "repo")
            src = os.path.join(tmp, "src")
            conn = {"c1": {"id": "/providers/microsoft.powerapps/apis/shared_sharepointonline", "dataSets": {
                "https://northwind.sharepoint.com/sites/Ops_cts_Site": {"datasetOverride": {"environmentVariableName": "cts_Site"},
                                                                         "dataSources": {"Orders": {"tableName": GUID_A,
                                                                                                    "tableNameOverride": {"environmentVariableName": "cts_List"}}}}}}}
            deps = {"cdsdependencies": [{"componenttype": 380, "logicalname": "cts_Site"}, {"componenttype": 380, "logicalname": "cts_List"}]}
            write(src, "solution.xml", """<ImportExportXml><SolutionManifest><UniqueName>Canvas</UniqueName><Version>1.2.0.0</Version>
<Managed>0</Managed><Publisher><UniqueName>contoso</UniqueName><CustomizationPrefix>cts</CustomizationPrefix></Publisher>
<RootComponents /><MissingDependencies /></SolutionManifest></ImportExportXml>""")
            write(src, "customizations.xml", "<ImportExportXml><CanvasApps><CanvasApp><Name>cts_app</Name><DisplayName>Orders</DisplayName>"
                  "<ConnectionReferences>{}</ConnectionReferences><CdsDependencies>{}</CdsDependencies></CanvasApp></CanvasApps>"
                  "</ImportExportXml>".format(json.dumps(conn).replace("&", "&amp;"), json.dumps(deps)))
            for schema in ("cts_Site", "cts_List"):
                write(src, "environmentvariabledefinitions/{0}/environmentvariabledefinition.xml".format(schema),
                      '<environmentvariabledefinition schemaname="{0}"><type>100000004</type></environmentvariabledefinition>'.format(schema))
            os.makedirs(os.path.join(repo, "exports"))
            zip_path = os.path.join(repo, "exports", "Canvas_1_2.zip")
            with zipfile.ZipFile(zip_path, "w") as archive:
                for base, _, files in os.walk(src):
                    for name in files:
                        full = os.path.join(base, name)
                        archive.write(full, os.path.relpath(full, src))
            write(repo, "deploy/test.json", {"EnvironmentVariables": [{"SchemaName": "cts_Site", "Value": "https://northwind.sharepoint.com/sites/OpsTest"},
                                                                      {"SchemaName": "cts_List", "Value": "#{ListId}#"}], "ConnectionReferences": []})
            result = alm_scan.scan(zip_path, repo_root=repo)
            rules = {f["rule_id"] for f in result["findings"]}
            self.assertNotIn("URL-002", rules)
            self.assertNotIn("ENV-006", rules)
            self.assertNotIn("CFG-001", rules)
            self.assertEqual(result["solutions"][0]["canvas_apps"], ["Orders"])
            self.assertIn("shared_sharepointonline", result["solutions"][0]["connectors_used"])
            self.assertEqual(result["deployment_settings_files"], [{"file": "deploy/test.json", "stage": "test"}])
            self.assertTrue(all(f["file"].startswith("exports/Canvas_1_2.zip!") for f in result["findings"] if f["file"] and "deploy/" not in f["file"]))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ParserTests(unittest.TestCase):
    def test_mini_yaml(self):
        text = """Root:
  '@attr': 'it''s'
  Plain: 'value: with colon'
  Empty:
  Items:
  - '@type': 1
    '@name': first
  - second
  Folded: 'line one
    line two'
  Block: |
    a
    b
  Json: '{}'
  Url: https://example.com/x
"""
        data = alm_scan.MiniYaml(text).parse()
        root = data["Root"]
        self.assertEqual(root["@attr"], "it's")
        self.assertEqual(root["Plain"], "value: with colon")
        self.assertIsNone(root["Empty"])
        self.assertEqual(root["Items"][0], {"@type": "1", "@name": "first"})
        self.assertEqual(root["Items"][1], "second")
        self.assertEqual(root["Folded"], "line one line two")
        self.assertEqual(root["Block"], "a\nb")
        self.assertEqual(root["Json"], "{}")
        self.assertEqual(root["Url"], "https://example.com/x")
        for bad in ("Root:\n  Plain: value: with colon\n", "Root:\n  Plain: first line\n    second: line\n", "Root:\n  Plain: ends:\n"):
            with self.assertRaises(alm_scan.UnsupportedYaml, msg=bad):
                alm_scan.MiniYaml(bad).parse()
        self.assertEqual(alm_scan.MiniYaml("A:\n  Time: 10:30\n  Url: http://x/y?a=b\n").parse(),
                         {"A": {"Time": "10:30", "Url": "http://x/y?a=b"}})
        # Dataverse Git integration writes attributes under a scalar value (real publisher.yml output).
        quirk = "Publisher:\n  EMailAddress: alm@contoso-corp.com\n    '@xsi:nil': true\n    '@xmlns:xsi': http://www.w3.org/x\n  Prefix: cts\n"
        self.assertEqual(alm_scan.MiniYaml(quirk).parse(), {"Publisher": {"EMailAddress": "alm@contoso-corp.com", "Prefix": "cts"}})

    def test_xml_to_dict_matches_yaml_shape(self):
        _, data = alm_scan.parse_xml_text('<A x="1"><B>t</B><B>u</B><C y="2">z</C></A>')
        self.assertEqual(data, {"@x": "1", "B": ["t", "u"], "C": {"@y": "2", "#text": "z"}})


class ClassifierTests(unittest.TestCase):
    def rules(self, text, context="generic"):
        return [r for r, _, _ in alm_scan.classify_string(text, context)]

    def test_microsoft_generated_urls_are_ignored(self):
        url = ("https://docserverpwaprodeus.blob.core.windows.net/abc/appdynamicresources/x.bundle.js"
               "?sv=2018-03-28&sr=b&sig=AbCdEfGhIjKlMnOpQrStUvWxYz0123456789%3D")
        self.assertEqual(self.rules(url, "canvas"), [])

    def test_odata_annotation_is_not_an_email(self):
        self.assertEqual(self.rules("item?['cr1_x@OData.Community.Display.V1.FormattedValue']", "flow"), [])

    def test_tenant_email_reported_once_as_email(self):
        self.assertEqual(self.rules("admin@contoso1.onmicrosoft.com", "flow"), ["URL-007"])

    def test_expressions_are_not_secrets(self):
        self.assertEqual(self.rules('{"password": "@parameters(\'pwd\')", "client_secret": "${{ secrets.X }}"}'), [])

    def test_key_vault_reference_is_valid(self):
        ref = "/subscriptions/0000/resourceGroups/rg/providers/Microsoft.KeyVault/vaults/kv/secrets/api"
        self.assertTrue(alm_scan.RE_KEYVAULT_REF.match(ref))

    def test_large_input_is_fast(self):
        import time
        blob = ("QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo" * 40000) + " https://contoso-dev.crm.dynamics.com "
        start = time.time()
        rules = self.rules(blob, "canvas")
        self.assertIn("URL-001", rules)
        self.assertLess(time.time() - start, 3.0)


class CliTests(ScannerTestCase):
    def run_cli(self, *args):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            try:
                code = alm_scan.main(list(args))
            except SystemExit as exc:
                code = exc.code
        return code, buffer.getvalue()

    def test_fail_on_critical(self):
        out = os.path.join(self.tmp, "out.md")
        code, _ = self.run_cli(self.bad_root, "--format", "markdown", "--output", out, "--fail-on", "critical")
        self.assertEqual(code, 2)
        with open(out, encoding="utf-8") as handle:
            text = handle.read()
        for heading in ("# ALM REVIEW", "## Deployment blockers", "## Critical", "## Warnings",
                        "## Environment-specific dependencies", "## Recommended remediation", "## Inventory"):
            self.assertIn(heading, text)

    def test_clean_repo_passes_warning_gate(self):
        out = os.path.join(self.tmp, "clean.json")
        code, _ = self.run_cli(self.clean_root, "--output", out, "--fail-on", "warning")
        self.assertEqual(code, 0)


def xml_solution(root, folder, name, root_components="", missing="", managed=0):
    prefix = folder + "/" if folder else ""
    write(root, prefix + "Other/Solution.xml", """<ImportExportXml><SolutionManifest><UniqueName>{0}</UniqueName><Version>1.2.0.0</Version>
<Managed>{1}</Managed><Publisher><UniqueName>contoso</UniqueName><CustomizationPrefix>cts</CustomizationPrefix></Publisher>
<RootComponents>{2}</RootComponents><MissingDependencies>{3}</MissingDependencies></SolutionManifest></ImportExportXml>""".format(
        name, managed, root_components, missing))
    write(root, prefix + "Other/Customizations.xml", "<ImportExportXml />")


def solution_zip(path, name, managed=1, extra=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("solution.xml", """<ImportExportXml><SolutionManifest><UniqueName>{0}</UniqueName><Version>1.2.0.0</Version>
<Managed>{1}</Managed><Publisher><UniqueName>contoso</UniqueName><CustomizationPrefix>cts</CustomizationPrefix></Publisher>
<RootComponents /><MissingDependencies /></SolutionManifest></ImportExportXml>""".format(name, managed) if name else "<ImportExportXml/>")
        archive.writestr("customizations.xml", "<ImportExportXml />")
        for member, content in (extra or {}).items():
            archive.writestr(member, content)
    return path


SECRETS = ("Pa55w0rd-Real-42", "changeme-Prod-7", "AbCdEfGhIjKlMnOpQrStUv123", "Zm9vYmFyYmF6cXV4MTIzNDU2Nzg5MA",
           "QwErTyUiOpAsDfGhJkLz", "s3cr3t-Value-99", "Hunter2Secret99", "ZxCvBnMaSdFgHjKlQwErTy")


class ReviewHardeningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alm-hard-")
        self.root = os.path.join(self.tmp, "repo")
        build_clean_yaml_repo(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def flow_path(self):
        return os.path.join(self.root, "modernflows", GUID_A, "SyncOrders-{}.json".format(GUID_A.upper()))

    def add_flow_actions(self, actions):
        with open(self.flow_path(), encoding="utf-8") as handle:
            data = json.load(handle)
        data["properties"]["definition"]["actions"].update(actions)
        write(self.root, os.path.relpath(self.flow_path(), self.root).replace("\\", "/"), data)

    def cli(self, *args):
        stderr = io.StringIO()
        with redirect_stdout(io.StringIO()), unittest.mock.patch("sys.stderr", stderr):
            try:
                code = alm_scan.main(list(args))
            except SystemExit as exc:
                code = exc.code
        return code, stderr.getvalue()

    def test_secrets_are_found_and_never_printed(self):
        self.add_flow_actions({
            "Call": {"type": "Http", "inputs": {"method": "GET", "uri": "https://api.contoso-corp.com/x",
                                                "authentication": {"type": "Basic", "username": "svc", "password": "Pa55w0rd-Real-42"}}},
            "Call2": {"type": "Http", "inputs": {"uri": "https://api.contoso-corp.com/y",
                                                 "authentication": {"type": "Basic", "username": "svc", "password": "changeme-Prod-7"}}},
            "Blob": {"type": "Compose", "inputs": "https://acct.blob.core.windows.net/c/f.txt?sv=2022-11-02&sig=AbCdEfGhIjKlMnOpQrStUv123%3D"},
            "Bus": {"type": "Compose", "inputs": "Endpoint=sb://ns.servicebus.windows.net/;SharedAccessKeyName=Root;"
                                                 "SharedAccessKey=Zm9vYmFyYmF6cXV4MTIzNDU2Nzg5MA=="},
            "Hook": {"type": "Compose", "inputs": "https://prod-1.westus.logic.azure.com/w?sig=QwErTyUiOpAsDfGhJkLz&api-version=1"}})
        write(self.root, "environmentvariabledefinitions/cts_SiteUrl/environmentvariablevalues.json",
              {"environmentvariablevalues": {"environmentvariablevalue": {
                  "@schemaname": "cts_SiteUrl", "value": "{\"clientSecret\": \"s3cr3t-Value-99\"}"}}})
        write(self.root, ".github/workflows/manual.yml", """name: manual
on: workflow_dispatch
jobs:
  go:
    environment: test
    runs-on: windows-latest
    steps:
      - run: pac auth create --url https://org.crm.dynamics.com --password Hunter2Secret99 --username u@contoso-corp.com && pac solution import --path out/ContosoCore_managed.zip --settings-file deploy/settings/test.json
""")
        settings = os.path.join(self.root, "deploy", "settings", "test.json")
        with open(settings, encoding="utf-8") as handle:
            data = json.load(handle)
        data["EnvironmentVariables"][0]["Value"] = "https://prod-sp.contoso-corp.com/x?sig=ZxCvBnMaSdFgHjKlQwErTy"
        write(self.root, "deploy/settings/test.json", data)

        result = alm_scan.scan(self.root)
        printed = json.dumps(result, ensure_ascii=False) + alm_scan.render_markdown(result)
        for secret in SECRETS:
            self.assertNotIn(secret, printed)
        sec = [f["evidence"] for f in result["findings"] if f["rule_id"] == "SEC-001"]
        self.assertEqual(sum(e.startswith("credential assignment: ") for e in sec), 2)  # HTTP passwords, incl. 'changeme...'
        self.assertTrue(any(e.startswith("credential assignment in current value") for e in sec))
        self.assertTrue(any(e.startswith("SAS signature") for e in sec))  # signed blob URL claimed as URL-010
        self.assertTrue(any(e.startswith("connection string account key") for e in sec))
        self.assertEqual(len([f for f in result["findings"] if f["rule_id"] == "URL-004"]), 1)
        self.assertIn("pac auth create --username", [f["evidence"] for f in result["findings"] if f["rule_id"] == "DPL-004"])
        stg = [f["evidence"] for f in result["findings"] if f["rule_id"] == "STG-005"]
        self.assertIn("cts_SiteUrl points to host prod-sp.contoso-corp.com in a 'test' settings file", stg)

    def test_hostile_strings_stay_linear(self):
        start = time.time()
        self.assertIsNone(alm_scan.RE_RECORD_BIND.search("a" * 200000))
        urls = " ".join("https://api{}-dev.example.org/p".format(i) for i in range(30000))
        hits = alm_scan.classify_string(urls, "flow")
        self.assertEqual(len([h for h in hits if h[0] == "URL-005"]), 30000)
        self.assertLess(time.time() - start, 10)

    def test_shared_or_recursive_yaml_graphs_are_rejected(self):
        self.assertIsNone(alm_scan.load_yaml_text("a: &x\n  k: v\nb: *x\n"))
        self.assertIsNone(alm_scan.load_yaml_text("a: {k: v}\n"))  # flow collections are not machine-generated output
        self.assertEqual(alm_scan.load_yaml_text("a:\n  k: v\nb:\n- k: v\n"), {"a": {"k": "v"}, "b": [{"k": "v"}]})
        self.assertIsNone(alm_scan._find_value(functools.reduce(lambda acc, _: {"x": acc}, range(500), {"value": "deep"})))

    def test_component_paths_cannot_escape_the_solution(self):
        write(self.tmp, "outside/secret.json", {"url": "https://outside.sharepoint.com/sites/leak"})
        path = os.path.join(self.root, "solutions", "ContosoCore", "solutioncomponents.yml")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        write(self.root, "solutions/ContosoCore/solutioncomponents.yml", text + "  - '@path': /../outside\n")
        result = alm_scan.scan(self.root)
        self.assertNotIn("outside.sharepoint.com", json.dumps(result))
        self.assertFalse(result["complete"])
        self.assertTrue(any("points outside the solution" in (f["evidence"] or "") for f in result["findings"] if f["rule_id"] == "SCN-001"))

    def test_output_replaces_a_symlink_instead_of_following_it(self):
        target, link = os.path.join(self.tmp, "victim.txt"), os.path.join(self.tmp, "alm-scan.json")
        write(self.tmp, "victim.txt", "keep me")
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("symbolic links are not available")
        alm_scan.write_output(link, "{}")
        self.assertFalse(os.path.islink(link))
        with open(target, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "keep me")

    def test_incomplete_scan_is_reported_and_fails_the_gate(self):
        write(self.root, "modernflows/{}/Broken-{}.json".format(GUID_A, GUID_A.upper()), "{not json")
        solution_zip(os.path.join(self.root, "NoName_1_0.zip"), None)
        result = alm_scan.scan(self.root)
        reasons = [f["evidence"] for f in result["findings"] if f["rule_id"] == "SCN-001"]
        self.assertFalse(result["complete"])
        self.assertTrue(any("not valid JSON" in r for r in reasons))
        self.assertTrue(any("manifest could not be read" in r for r in reasons))
        self.assertEqual([s["name"] for s in result["solutions"]], ["ContosoCore"])
        code, stderr = self.cli(self.root, "--output", os.path.join(self.tmp, "r.json"), "--fail-on", "critical")
        self.assertEqual(code, 2)
        self.assertIn("Scan incomplete", stderr)

    def test_extraction_errors_exit_cleanly(self):
        path = os.path.join(self.tmp, "Crc_1_0.zip")
        solution_zip(path, "Crc", extra={"payload.txt": "A" * 64})
        with open(path, "rb") as handle:
            data = bytearray(handle.read())
        data[data.find(b"A" * 64)] = ord("B")
        with open(path, "wb") as handle:
            handle.write(bytes(data))
        code, stderr = self.cli(path)
        self.assertEqual(code, 2)
        self.assertIn("cannot extract Crc_1_0.zip", stderr)

    def test_dedupe_keeps_each_location_and_overflow_keeps_effective_severity(self):
        findings = alm_scan.Findings()
        findings.add("URL-002", "a.json", 3, "https://x.sharepoint.com/sites/a")
        findings.add("URL-002", "a.json", 9, "https://x.sharepoint.com/sites/a")
        for number in range(12):
            findings.add("CFG-002", "s.json", None, "environment variable v{}".format(number), severity="Warning")
        items = findings.finalize()
        self.assertEqual(len([i for i in items if i["rule_id"] == "URL-002"]), 2)
        overflow = [i for i in items if i["rule_id"] == "CFG-002" and i["title"].endswith("(additional occurrences)")]
        self.assertEqual([i["severity"] for i in overflow], ["Warning"])
        self.assertFalse(any(i["severity"] == "Critical" for i in items))

    def test_active_dependency_provided_by_another_scanned_solution(self):
        repo = os.path.join(self.tmp, "multi")
        os.makedirs(os.path.join(repo, ".git"))
        xml_solution(repo, "src/App", "App", missing='<MissingDependency><Required type="1" schemaName="cts_shared" '
                     'displayName="Shared" solution="Active" /><Dependent type="2" schemaName="cts_x" displayName="X" /></MissingDependency>')
        xml_solution(repo, "src/Base", "Base", root_components='<RootComponent type="1" schemaName="cts_shared" behavior="0" />')
        result = alm_scan.scan(repo)
        rules = {(f["rule_id"], f["solution"]) for f in result["findings"]}
        self.assertNotIn(("DEP-002", "App"), rules)
        self.assertTrue(any(f["rule_id"] == "DEP-003" and "'Base'" in f["evidence"] for f in result["findings"]))

    def test_packages_are_scanned_next_to_unpacked_source(self):
        repo = os.path.join(self.tmp, "mixed")
        xml_solution(repo, "src/App", "App")
        solution_zip(os.path.join(repo, "exports", "App_1_2_managed.zip"), "App")
        solution_zip(os.path.join(repo, "exports", "Other_1_0_managed.zip"), "Other")
        result = alm_scan.scan(repo)
        self.assertEqual(sorted(s["name"] for s in result["solutions"]), ["App", "App", "Other"])
        self.assertEqual([d["solution"] for d in result["duplicate_packages"]], ["App"])
        self.assertNotIn("LAY-003", {f["rule_id"] for f in result["findings"]})  # managed release package, not source

    def test_root_level_pipeline_and_settings_are_classified(self):
        repo = os.path.join(self.tmp, "rootxml")
        xml_solution(repo, "", "App")
        write(repo, "azure-pipelines.yml", "steps:\n- task: PowerPlatformImportSolution@2\n  inputs:\n    SolutionInputFile: App_managed.zip\n")
        write(repo, "settings.test.json", {"EnvironmentVariables": [], "ConnectionReferences": []})
        result = alm_scan.scan(repo)
        self.assertEqual([p["file"] for p in result["pipelines"]], ["azure-pipelines.yml"])
        self.assertEqual([s["file"] for s in result["deployment_settings_files"]], ["settings.test.json"])

    def test_each_import_is_judged_on_its_own_options(self):
        text = """name: two
on: workflow_dispatch
jobs:
  test:
    environment: test
    runs-on: ubuntu-latest
    steps:
      - uses: microsoft/powerplatform-actions/import-solution@v1
        with:
          solution-file: out/ContosoCore_managed.zip
          use-deployment-settings-file: true
          deployment-settings-file: deploy/settings/test.json
  prod:
    environment: production
    runs-on: ubuntu-latest
    steps:
      - uses: microsoft/powerplatform-actions/import-solution@v1
        with:
          solution-file: out/ContosoCore_managed.zip
"""
        write(self.root, ".github/workflows/two.yml", text)
        second = text.splitlines().index("      - uses: microsoft/powerplatform-actions/import-solution@v1", 10) + 1
        result = alm_scan.scan(self.root)
        lines = [f["line"] for f in result["findings"] if f["rule_id"] == "DPL-002" and f["file"].endswith("two.yml")]
        self.assertEqual(lines, [second])

    def test_empty_template_used_by_an_import_is_blocking(self):
        write(self.root, "deploy/template.json", {
            "EnvironmentVariables": [{"SchemaName": "cts_SiteUrl", "Value": ""}, {"SchemaName": "cts_ListId", "Value": ""}],
            "ConnectionReferences": [{"LogicalName": "cts_sharepoint", "ConnectionId": "",
                                      "ConnectorId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"}]})
        before = [f["severity"] for f in alm_scan.scan(self.root)["findings"]
                  if f["rule_id"] == "CFG-003" and f["file"] == "deploy/template.json"]
        self.assertEqual(before, ["Info"])
        write(self.root, ".github/workflows/tpl.yml", """name: tpl
on: workflow_dispatch
jobs:
  go:
    environment: test
    runs-on: ubuntu-latest
    steps:
      - uses: microsoft/powerplatform-actions/import-solution@v1
        with:
          solution-file: out/ContosoCore_managed.zip
          use-deployment-settings-file: true
          deployment-settings-file: deploy/template.json
""")
        after = [f["severity"] for f in alm_scan.scan(self.root)["findings"]
                 if f["rule_id"] == "CFG-003" and f["file"] == "deploy/template.json"]
        self.assertIn("Critical", after)
        self.assertNotIn("Info", after)


class ReviewRoundTwoTests(unittest.TestCase):
    """Regression tests for the second automated review of PR #6733."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alm-r2-")
        self.root = os.path.join(self.tmp, "repo")
        build_clean_yaml_repo(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def scn(self, result):
        return [(f["file"], f["evidence"]) for f in result["findings"] if f["rule_id"] == "SCN-001"]

    def workflow(self, name, body):
        write(self.root, ".github/workflows/" + name, "name: x\non: workflow_dispatch\njobs:\n  go:\n    environment: test\n"
                                                      "    runs-on: ubuntu-latest\n    steps:\n" + body)

    def test_unreadable_inputs_make_the_scan_incomplete(self):
        with open(os.path.join(self.root, "modernflows", GUID_A, "Binary.js"), "wb") as handle:
            handle.write(b"var a = 1;\x00\x00\x00")
        write(self.root, "solutions/ContosoCore/missingdependencies.yml", "MissingDependencies: {MissingDependency: [a]}\n")
        write(self.root, "environmentvariabledefinitions/cts_SiteUrl/environmentvariablevalues.json", "{broken")
        write(self.root, "deploy/settings/uat.json", '{"EnvironmentVariables": [ {"SchemaName": ')
        write(self.root, "modernflows/{}/Empty-{}.json".format(GUID_CHILD, GUID_CHILD.upper()), "")
        write(self.root, "environmentvariabledefinitions/cts_ListId/environmentvariabledefinition.yml", "- just\n- a list\n")
        result = alm_scan.scan(self.root)
        reasons = " | ".join("{} {}".format(f, e) for f, e in self.scn(result))
        self.assertFalse(result["complete"])
        for expected in ("Binary.js", "missingdependencies.yml", "environmentvariablevalues.json", "uat.json",
                         "Empty-", "environmentvariabledefinition.yml"):
            self.assertIn(expected, reasons)

    def test_decoding_does_not_guess_utf16(self):
        self.assertEqual(alm_scan.decode_bytes("été café".encode("cp1252")), "été café")
        self.assertEqual(alm_scan.decode_bytes("\ufeffhi".encode("utf-16")), "\ufeffhi".encode("utf-16").decode("utf-16"))
        self.assertIsNone(alm_scan.decode_bytes(b"a\x00b\x00"))

    def test_redaction_gaps_are_closed(self):
        self.assertEqual(alm_scan.redact("abc12345"), "[redacted]")
        self.assertEqual(alm_scan.redact("Pa55w0rd-NotReal-123"), "Pa55…[redacted]")
        self.assertNotIn("SIGVALUE123456", alm_scan.scrub("https://a.blob.core.windows.net/c?sv=1&amp;sig=SIGVALUE123456"))
        self.assertNotIn("secretvalue12345", alm_scan.scrub("password: @secretvalue12345"))
        self.assertNotIn("horse battery", alm_scan.scrub('"apiKey": "correct horse battery staple"'))
        self.assertIn("@{parameters('x')}", alm_scan.scrub("password: @{parameters('x')}"))
        self.assertEqual([h[2] for h in alm_scan.secret_hits('"password": "correct horse battery"')], ["correct horse battery"])
        self.assertIsNone(alm_scan.SAFE_SECRET_VALUE.search("Abcsecrets.Value99"))

    def test_plain_text_environment_values_are_not_printed(self):
        write(self.root, "environmentvariabledefinitions/cts_ListId/environmentvariablevalues.json",
              {"environmentvariablevalues": {"environmentvariablevalue": {"@schemaname": "cts_ListId", "value": "Zq8vN3kLp2Xr7TbW"}}})
        result = alm_scan.scan(self.root)
        self.assertNotIn("Zq8vN3kLp2Xr7TbW", json.dumps(result) + alm_scan.render_markdown(result))
        self.assertTrue([f for f in result["findings"] if f["rule_id"] == "ENV-001"])
        self.assertNotIn("battery", alm_scan.displayable("correct horse battery staple", {"type": "String"}, "cts_ApiKey"))
        self.assertNotIn("newsletter", alm_scan.displayable("Monthly newsletter", {"type": "String"}, "cts_Subject"))

    def test_pipeline_comments_block_scalars_and_per_command_imports(self):
        self.workflow("ci.yml", """      - run: echo build
        # password: OldSecret-Value-77
      # - uses: microsoft/powerplatform-actions/import-solution@v1
      - uses: microsoft/powerplatform-actions/pack-solution@v1
        with:
          solution-file: out/ContosoCore_unmanaged.zip
          solution-type: Unmanaged
      - uses: microsoft/powerplatform-actions/pack-solution@v1
        with:
          solution-file: out/ContosoCore_managed.zip
          solution-type: Managed
      - uses: microsoft/powerplatform-actions/import-solution@v1
        with:
          client-secret: |-
            BlockSecret-Value-88
          solution-file: out/ContosoCore_unmanaged.zip
          use-deployment-settings-file: true
      - run: |
          pac solution import --path out/ContosoCore_managed.zip --settings-file deploy/settings/test.json
          pac solution import --path out/ContosoCore_managed.zip
""")
        result = alm_scan.scan(self.root)
        mine = [f for f in result["findings"] if (f["file"] or "").endswith("ci.yml")]
        text = json.dumps(mine)
        self.assertNotIn("OldSecret-Value-77", text)
        self.assertNotIn("BlockSecret-Value-88", text)
        self.assertEqual(sorted(f["line"] for f in mine if f["rule_id"] == "DPL-003"), [9, 22])
        lines = {f["rule_id"]: [] for f in mine}
        for f in mine:
            lines[f["rule_id"]].append((f["line"], f["severity"]))
        self.assertEqual(lines["DPL-001"], [(19, "Critical")])  # the unmanaged package, despite the managed build
        self.assertEqual(sorted(lines["DPL-002"]), [(19, "Warning"), (27, "Warning")])  # switch without a path; pac without settings
        self.assertNotIn(10, [l for l, _ in lines.get("DPL-002", []) + lines.get("DPL-011", [])])  # commented import

    def test_flow_parameter_defaults_and_skipped_paths(self):
        path = os.path.join(self.root, "modernflows", GUID_A, "SyncOrders-{}.json".format(GUID_A.upper()))
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        params = data["properties"]["definition"]["parameters"]
        params["BaseUrl"] = {"defaultValue": "https://orders-dev.contoso-corp.com/api", "type": "String"}
        params["Site (cts_SiteUrl)"]["metadata"]["note"] = "https://acct.blob.core.windows.net/c?sv=1&sig=" + "S" * 24
        write(self.root, os.path.relpath(path, self.root).replace("\\", "/"), data)
        result = alm_scan.scan(self.root)
        rules = {(f["rule_id"], (f["evidence"] or "")[:40]) for f in result["findings"] if "SyncOrders" in (f["file"] or "")}
        self.assertIn(("URL-005", "https://orders-dev.contoso-corp.com/api"), rules)
        self.assertTrue(any(r == "SEC-001" for r, _ in rules))
        self.assertNotIn("S" * 24, json.dumps(result))

    def test_folder_mode_reports_bad_packages_and_keeps_good_ones(self):
        exports = os.path.join(self.tmp, "exports")
        solution_zip(os.path.join(exports, "Good_1_0.zip"), "Good")
        os.makedirs(exports, exist_ok=True)
        with open(os.path.join(exports, "Broken_1_0.zip"), "w", encoding="utf-8") as handle:
            handle.write("not a zip")
        crc = solution_zip(os.path.join(exports, "Crc_1_0.zip"), "Crc", extra={"payload.txt": "A" * 64})
        with open(crc, "rb") as handle:
            data = bytearray(handle.read())
        data[data.find(b"A" * 64)] = ord("B")
        with open(crc, "wb") as handle:
            handle.write(bytes(data))
        result = alm_scan.scan(exports)
        self.assertEqual([s["name"] for s in result["solutions"]], ["Good"])
        reasons = " ".join(f + " " + e for f, e in self.scn(result))
        self.assertIn("Broken_1_0.zip", reasons)
        self.assertIn("Crc_1_0.zip", reasons)

    def test_settings_files_are_tied_to_the_solution_they_configure(self):
        repo = os.path.join(self.tmp, "multi")
        os.makedirs(os.path.join(repo, ".git"))
        for name in ("Alpha", "Beta"):
            xml_solution(repo, "src/" + name, name)
            write(repo, "src/{0}/Other/Customizations.xml".format(name), """<ImportExportXml><connectionreferences>
<connectionreference connectionreferencelogicalname="cts_{0}_sp"><connectorid>/providers/Microsoft.PowerApps/apis/shared_sharepointonline</connectorid></connectionreference>
</connectionreferences></ImportExportXml>""".format(name.lower()))
        write(repo, "deploy/unrelated.json", {"EnvironmentVariables": [{"SchemaName": "zz_other", "Value": "x"}], "ConnectionReferences": []})
        write(repo, "deploy/shared.json", {"EnvironmentVariables": [], "ConnectionReferences": [
            {"LogicalName": "cts_alpha_sp", "ConnectionId": "c1", "ConnectorId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"},
            {"LogicalName": "cts_beta_sp", "ConnectionId": "c2", "ConnectorId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"}]})
        result = alm_scan.scan(repo)
        cfg = [(f["file"], f["severity"]) for f in result["findings"] if f["rule_id"] == "CFG-002"]
        self.assertNotIn("deploy/unrelated.json", [f for f, _ in cfg])
        self.assertTrue(all(s == "Info" for f, s in cfg if f == "deploy/shared.json"))

    def test_hostile_yaml_and_interleaved_urls_stay_fast(self):
        start = time.time()
        long_line = "a" * 200000
        with self.assertRaises(alm_scan.UnsupportedYaml):
            alm_scan.MiniYaml("key: value\n" + long_line + "\n").parse()
        quoted = "k: \"" + "\n".join("w{}".format(i) for i in range(40000)) + "\"\n"
        self.assertTrue(alm_scan.MiniYaml(quoted).parse()["k"].startswith("w0 w1"))
        mixed = " ".join("https://org{0}.crm.dynamics.com https://t{0}.sharepoint.com/sites/s".format(i) for i in range(20000))
        hits = alm_scan.classify_string(mixed, "flow")
        self.assertEqual(len([h for h in hits if h[0] == "URL-001"]), 20000)
        self.assertLess(time.time() - start, 15)

    def test_stale_package_keeps_only_its_differences(self):
        repo = os.path.join(self.tmp, "dup")
        xml_solution(repo, "src/App", "App")
        write(repo, "src/App/WebResources/cfg.js", "var u = 'https://app-dev.contoso-corp.com';")
        solution_zip(os.path.join(repo, "App_1_2.zip"), "App", managed=0, extra={
            "WebResources/cfg.js": "var u = 'https://app-dev.contoso-corp.com';",
            "WebResources/old.js": "var k = {\"apiKey\": \"Stale-Package-Key-99\"};"})
        result = alm_scan.scan(repo)
        package = [f for f in result["findings"] if (f["file"] or "").startswith("App_1_2.zip!")]
        self.assertEqual({f["rule_id"] for f in package}, {"SEC-001"})
        self.assertEqual(len([f for f in result["findings"] if f["rule_id"] == "URL-005"]), 1)
        self.assertNotIn("Stale-Package-Key-99", json.dumps(result))


class PrePushReviewTests(unittest.TestCase):
    """Regression tests for the independent pre-push review (round 3)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alm-r3-")
        self.root = os.path.join(self.tmp, "repo")
        build_clean_yaml_repo(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_hostile_patterns_stay_fast(self):
        start = time.time()
        alm_scan.classify_string("https://logic.azure.com&sig=x" * 2000, "flow")
        alm_scan.classify_string("https://a.b/appdynamicresources" * 3000, "flow")
        alm_scan.P_SECRET_INPUT.match("password: a" + " " * 20000 + "b")
        alm_scan.P_SECRET_INPUT.match("a_" * 20000 + "x: y")
        self.assertEqual(alm_scan.canvas_regions("<CanvasApps>" * 20000)[0], (0, 240000))
        self.assertLess(time.time() - start, 5)
        hits = alm_scan.classify_string("https://prod-1.westus.logic.azure.com/w?api=1&sig=AbCdEfGhIjKlMn", "flow")
        self.assertEqual([h[0] for h in hits if h[0] in ("URL-004", "SEC-001")], ["URL-004"])

    def test_prefixed_and_shell_secret_names_are_detected(self):
        write(self.root, ".github/workflows/env.yml", """name: env
on: workflow_dispatch
env:
  AZURE_CLIENT_SECRET: Xq8Q~realLookingSecretValue123
jobs:
  go:
    environment: test
    runs-on: ubuntu-latest
    steps:
      - run: export PP_CLIENT_SECRET=Yz9R~anotherSecretValue456 && pac auth create --applicationId x
""")
        result = alm_scan.scan(self.root)
        dpl = sorted(f["line"] for f in result["findings"] if f["rule_id"] == "DPL-003" and f["file"].endswith("env.yml"))
        self.assertEqual(dpl, [4, 10])
        text = json.dumps(result)
        self.assertNotIn("realLookingSecretValue123", text)
        self.assertNotIn("anotherSecretValue456", text)
        self.assertTrue(alm_scan.secret_hits('{"AZURE_CLIENT_SECRET": "Xq8Q~realLookingSecret"}'))

    def test_password_in_url_is_a_secret_and_never_printed(self):
        value = "https://svc-account:Pr0dS3cretPass@api.contoso-dev.com/orders"
        hits = alm_scan.classify_string(value, "flow")
        self.assertIn("SEC-001", [h[0] for h in hits])
        self.assertNotIn("URL-007", [h[0] for h in hits])
        self.assertFalse(any("Pr0dS3cretPass" in h[1] for h in hits))
        self.assertNotIn("Pr0dS3cretPass", alm_scan.scrub(value))
        self.assertNotIn("Pr0dS3cretPass", alm_scan.displayable(value, {"type": "String"}, "cts_Url"))
        self.assertTrue(alm_scan.secret_hits("https://x:8443@api.contoso.com"))  # digits before '@' are a password
        self.assertFalse(alm_scan.secret_hits("https://host.contoso-corp.com:8443/orders?owner=a@contoso-corp.com"))

    def test_package_names_match_solutions_exactly(self):
        self.assertEqual(alm_scan.package_base("ContosoFlows_1_0_0_2_managed.zip"), "contosoflows")
        self.assertEqual(alm_scan.package_base("Contoso_managed.zip"), "contoso")
        self.assertEqual(alm_scan.package_base("contoso-v2.zip"), "contoso")

    def test_damaged_archives_and_config_files_are_reported_without_crashing(self):
        path = os.path.join(self.root, "icons.zip")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("a.txt", "x")
        with open(path, "rb") as handle:
            data = bytearray(handle.read().replace(b"a.txt", b"a\xff\xfe.t"))
        local, central = data.find(b"PK\x03\x04"), data.find(b"PK\x01\x02")
        for flags_at in (local + 6, central + 8):  # general-purpose flags: set bit 11 (UTF-8 file names)
            data[flags_at:flags_at + 2] = (int.from_bytes(data[flags_at:flags_at + 2], "little") | 0x800).to_bytes(2, "little")
        with open(path, "wb") as handle:
            handle.write(bytes(data))
        with self.assertRaises(UnicodeDecodeError):
            zipfile.ZipFile(path)
        write(self.root, "publishers/contoso/publisher.yml", "")
        write(self.root, "deploy/settings/uat.json", "{broken")
        result = alm_scan.scan(self.root)
        reasons = " ".join(f["file"] for f in result["findings"] if f["rule_id"] == "SCN-001")
        self.assertIn("publisher.yml", reasons)
        self.assertIn("uat.json", reasons)
        self.assertIn("icons.zip", reasons)

    def test_explicit_unmanaged_export_is_a_blocker(self):
        write(self.root, ".github/workflows/rel.yml", """name: rel
on: workflow_dispatch
jobs:
  go:
    environment: test
    runs-on: ubuntu-latest
    steps:
      - uses: microsoft/powerplatform-actions/export-solution@v1
        with:
          solution-output-file: out/App.zip
          managed: false
      - uses: microsoft/powerplatform-actions/import-solution@v1
        with:
          solution-file: out/App.zip
          use-deployment-settings-file: true
""")
        result = alm_scan.scan(self.root)
        self.assertIn(("DPL-001", "Critical"), [(f["rule_id"], f["severity"]) for f in result["findings"]
                                                if f["file"].endswith("rel.yml")])

    def test_streamed_xml_memory_is_bounded(self):
        import tracemalloc
        path = os.path.join(self.tmp, "big.xml")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("<ImportExportXml><Entities>" + "<a><b/></a>" * 150000 + "</Entities><CanvasApps><CanvasApp><Name>x</Name>"
                         "</CanvasApp></CanvasApps></ImportExportXml>")
        tracemalloc.start()
        found = list(alm_scan.iter_xml_elements(path, {"CanvasApp"}, "canvas apps"))
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        self.assertEqual(found, [{"Name": "x"}])
        self.assertLess(peak, 8 * 1024 * 1024)

    def test_package_only_secret_is_kept_even_when_redacted_evidence_matches(self):
        repo = os.path.join(self.tmp, "dup")
        xml_solution(repo, "src/App", "App")
        write(repo, "src/App/WebResources/cfg.js", 'var c = {"apiKey": "abcd1234"};')
        solution_zip(os.path.join(repo, "App_1_2.zip"), "App", managed=0, extra={
            "WebResources/cfg.js": 'var c = {"apiKey": "abcd1234"};', "WebResources/old.js": 'var c = {"password": "zz9999yy"};'})
        result = alm_scan.scan(repo)
        files = sorted(f["file"] for f in result["findings"] if f["rule_id"] == "SEC-001")
        self.assertIn("App_1_2.zip!WebResources/old.js", files)
        self.assertIn("App_1_2.zip!WebResources/cfg.js", files)  # every copy of a credential must be removed

    def test_output_to_a_missing_folder_is_a_clean_error(self):
        stderr = io.StringIO()
        with redirect_stdout(io.StringIO()), unittest.mock.patch("sys.stderr", stderr):
            with self.assertRaises(SystemExit) as raised:
                alm_scan.main([self.root, "--output", os.path.join(self.tmp, "missing", "r.json")])
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("cannot write", stderr.getvalue())

    def test_app_config_json_is_not_a_damaged_settings_file(self):
        write(self.root, "src/Functions/appsettings.json", '{\n  // comment\n  "Logging": {}\n}')
        write(self.root, "src/Functions/local.settings.json", '{"IsEncrypted": false,}')
        write(self.root, ".vscode/settings.json", '{\n  // editor\n}')
        write(self.root, "deploy/arm/main.parameters.json", '{ /* ARM allows comments */ }')
        result = alm_scan.scan(self.root)
        self.assertTrue(result["complete"])
        self.assertFalse([f for f in result["findings"] if f["rule_id"] == "SCN-001"])
        for rel in ("deploy/settings/uat.json", "deploymentsettings.prod.json", "config/settings-test.json"):
            self.assertTrue(alm_scan.in_settings_location(rel), rel)

    def test_ui_labels_on_credential_keys_are_not_secrets(self):
        for text in ('{"lbl_password": "Enter your password"}', '{"confirm_password": "Confirm password"}',
                     "msg_password: 'Password is required'", '{"error_password": "Password:"}',
                     '{"password": "{password}"}'):
            self.assertFalse(alm_scan.secret_hits(text), text)
        for text in ('{"password": "correct horse battery staple"}', '{"password": "MyPassword2024"}',
                     '{"db_password": "Summer2024!"}'):
            self.assertTrue(alm_scan.secret_hits(text), text)

    def test_url_placeholders_and_query_strings_are_not_url_passwords(self):
        self.assertFalse(alm_scan.secret_hits("https://{username}:{password}@api.contoso.com"))
        self.assertFalse(alm_scan.secret_hits("https://api.contoso.com:8080?a=b@c.com"))
        self.assertTrue(alm_scan.secret_hits("https://svc:Pr0dS3cret@api.contoso.com"))


class ReviewRoundFourTests(unittest.TestCase):
    """Regression tests for the third automated review round (15 threads on 89da1ea9)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alm-r4-")
        self.root = os.path.join(self.tmp, "repo")
        build_clean_yaml_repo(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def sc_files(self, result):
        return " ".join("{} {}".format(f["file"], f["evidence"]) for f in result["findings"] if f["rule_id"] == "SCN-001")

    def test_yaml_parsing_does_not_depend_on_pyyaml(self):
        fake = unittest.mock.MagicMock()
        fake.safe_load.return_value = {"a": {"k": "v"}}
        with unittest.mock.patch.dict(sys.modules, {"yaml": fake}):
            self.assertIsNone(alm_scan.load_yaml_text("a: {k: v}\n"))
        fake.safe_load.assert_not_called()

    def test_labels_and_inventory_names_are_scrubbed(self):
        repo = os.path.join(self.tmp, "labels")
        xml_solution(repo, "", "App")
        data = flow({}, {})
        data["properties"]["displayName"] = 'Sync password="Hunter2Secret99"'
        write(repo, "Workflows/Sync-" + GUID_A.upper() + ".json", data)
        result = alm_scan.scan(repo)
        self.assertTrue(result["solutions"][0]["cloud_flows"])
        self.assertNotIn("Hunter2Secret99", json.dumps(result))
        findings = alm_scan.Findings()
        findings.add("SCN-001", "x.json", None, "e", component='flow pwd="Hunter2Secret99"')
        self.assertNotIn("Hunter2Secret99", json.dumps(findings.items))

    def test_encoded_query_separators_before_sig(self):
        callback = "https://prod-1.westus.logic.azure.com/w?api-version=1&amp;sp=x&amp;sig=AbCdEfGhIjKlMnOpQrStUv"
        self.assertIn("URL-004", [h[0] for h in alm_scan.classify_string(callback, "flow")])
        blob = "https://acct.blob.core.windows.net/c/f.txt?sv=2020-08-04&amp;sig=AbCdEfGhIjKlMnOpQrStUv%3D"
        self.assertIn("SAS signature", [h[1] for h in alm_scan.secret_hits(blob)])

    def test_long_passphrases_are_credentials(self):
        self.assertTrue(alm_scan.secret_hits('{"password": "correct horse battery staple purple monkey"}'))
        self.assertTrue(alm_scan.secret_hits('{"password": "my secret key is here"}'))
        self.assertFalse(alm_scan.secret_hits('{"lbl_password": "Please enter your password"}'))
        for message in ("Password must be at least 8 characters long.",
                        "Your password must contain at least one uppercase letter, one digit and one symbol",
                        "The password you entered is incorrect. Please try again."):
            self.assertFalse(alm_scan.secret_hits(json.dumps({"password": message})), message)
        self.assertTrue(alm_scan.secret_hits('{"password": "Summer 2024 Rocks4ever"}'))

    def test_numeric_url_passwords_are_detected_and_redacted(self):
        hits = alm_scan.classify_string("https://admin:84431234@api.contoso.com/orders", "flow")
        self.assertIn("SEC-001", [h[0] for h in hits])
        self.assertNotIn("84431234", json.dumps(hits))
        self.assertNotIn("84431234", alm_scan.scrub("https://admin:84431234@api.contoso.com/orders"))

    def test_env_values_show_only_clearly_safe_values(self):
        entry = {"type": "String"}
        self.assertNotIn("horse", alm_scan.displayable("Shared passphrase is correct horse battery", entry, "cts_Note"))
        shown = alm_scan.displayable('{"endpoint": "https://a.contoso.com", "opaque": "Zm9vYmFyYmF6cXV4"}', entry, "cts_Cfg")
        self.assertIn("endpoint", shown)
        self.assertNotIn("Zm9vYmFyYmF6cXV4", shown)
        self.assertEqual(alm_scan.displayable("https://contoso.sharepoint.com/sites/a", entry, "cts_Url"),
                         "https://contoso.sharepoint.com/sites/a")

    def test_symbolic_links_are_coverage_gaps(self):
        target = write(self.tmp, "outside/flow.json", "{}")
        agents = write(self.root, "AGENTS.md", "# agents")
        link_file = os.path.join(self.root, "modernflows", "linked.json")
        link_dir = os.path.join(self.root, "modernflows", GUID_A, "linkeddir")
        try:
            os.symlink(target, link_file)
            os.symlink(os.path.dirname(target), link_dir, target_is_directory=True)
            os.symlink(agents, os.path.join(self.root, "CLAUDE.md"))
        except (OSError, NotImplementedError):
            # No symlink privilege (Windows): simulate the links with plain entries reported as links.
            write(self.root, "modernflows/{}/linkeddir/inner.json".format(GUID_A), "{}")
            write(self.root, "modernflows/linked.json", "{}")
            write(self.root, "CLAUDE.md", "# agents")
            real = os.path.islink
            links = ("linked.json", "linkeddir", "CLAUDE.md")
            with unittest.mock.patch("os.path.islink", lambda p: os.path.basename(p) in links or real(p)):
                result = alm_scan.scan(self.root)
            self.assertNotIn("inner.json", json.dumps(result))
        else:
            result = alm_scan.scan(self.root)  # a scan error here must fail the test, not fall back to the simulation
        self.assertFalse(result["complete"])
        self.assertIn("linked.json", self.sc_files(result))
        self.assertIn("linkeddir", self.sc_files(result))
        self.assertNotIn("CLAUDE.md", self.sc_files(result))  # an unrelated link is not a coverage gap

    def test_unrelated_links_keep_the_scan_complete(self):
        write(self.root, "AGENTS.md", "# agents")
        real = os.path.islink
        with unittest.mock.patch("os.path.islink", lambda p: os.path.basename(p) == "AGENTS.md" or real(p)):
            result = alm_scan.scan(self.root)
        self.assertTrue(result["complete"])

    def test_stored_canvas_controls_are_checked_when_src_exists(self):
        repo = os.path.join(self.tmp, "canvas")
        xml_solution(repo, "", "App")
        os.makedirs(os.path.join(repo, "CanvasApps"))
        with zipfile.ZipFile(os.path.join(repo, "CanvasApps", "cts_app_DocumentUri.msapp"), "w") as archive:
            archive.writestr("Src/App.pa.yaml", "App:\n  Properties:\n    OnStart: =Set(x, 1)\n")
            archive.writestr("Controls/1.json", '{"Name": "Screen1", "password": "Hunter2Secret99"}')
        result = alm_scan.scan(repo)
        files = [f["file"] for f in result["findings"] if f["rule_id"] == "SEC-001"]
        self.assertTrue(any(f.endswith("!Controls/1.json") for f in files), files)
        self.assertNotIn("Hunter2Secret99", json.dumps(result))

    def test_large_settings_files_are_scanned(self):
        write(self.root, "deploy/settings/uat.json", {
            "EnvironmentVariables": [{"SchemaName": "cts_SiteUrl", "Value": "https://contoso.sharepoint.com/sites/orders-uat"}],
            "ConnectionReferences": [], "Notes": "x" * (3 * 1024 * 1024)})
        result = alm_scan.scan(self.root)
        self.assertIn("deploy/settings/uat.json", [s["file"] for s in result["deployment_settings_files"]])

    def test_continued_pac_auth_commands_are_checked_for_secrets(self):
        write(self.root, ".github/workflows/auth.yml", """name: auth
on: workflow_dispatch
jobs:
  go:
    environment: test
    runs-on: ubuntu-latest
    steps:
      - run: |
          pac auth create --url https://contoso-test.crm.dynamics.com \\
            --applicationId 00000000-0000-0000-0000-000000000001 \\
            --clientSecret Xq8QrealLookingSecret123 \\
            --tenant contoso.onmicrosoft.com
""")
        write(self.root, "scripts/auth.ps1", "pac auth create --url https://contoso-test.crm.dynamics.com `\n"
                                             "  --password Hunter2Secret99 `\n  --username svc@contoso-corp.com\n")
        result = alm_scan.scan(self.root)
        dpl = sorted((f["file"], f["line"]) for f in result["findings"] if f["rule_id"] == "DPL-003")
        self.assertIn((".github/workflows/auth.yml", 11), dpl)
        self.assertIn(("scripts/auth.ps1", 2), dpl)
        self.assertNotIn("Xq8QrealLookingSecret123", json.dumps(result))

    def test_duplicate_zip_entries_are_coverage_gaps(self):
        path = solution_zip(os.path.join(self.tmp, "dup", "App_1_0.zip"), "App", extra={"WebResources/cfg.js": "var a = 1;"})
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with zipfile.ZipFile(path, "a") as archive:
                archive.writestr("WebResources/cfg.js", 'var c = {"password": "Hunter2Secret99"};')
        result = alm_scan.scan(path)
        self.assertFalse(result["complete"])
        self.assertIn("duplicate entry", self.sc_files(result))

    def test_half_solution_zips_in_a_folder_are_coverage_gaps(self):
        folder = os.path.join(self.tmp, "exports")
        solution_zip(os.path.join(folder, "App_1_0_managed.zip"), "App")
        with zipfile.ZipFile(os.path.join(folder, "Broken_1_0.zip"), "w") as archive:
            archive.writestr("solution.xml", "<ImportExportXml/>")
        result = alm_scan.scan(folder)
        self.assertFalse(result["complete"])
        self.assertIn("Broken_1_0.zip", self.sc_files(result))

    def test_flow_files_without_a_definition_are_coverage_gaps(self):
        repo = os.path.join(self.tmp, "flows")
        xml_solution(repo, "", "App")
        write(repo, "Workflows/Empty-" + GUID_A.upper() + ".json", {"properties": {"definition": {}}})
        write(repo, "Workflows/Missing-" + GUID_CHILD.upper() + ".json", {"properties": {"displayName": "x"}})
        result = alm_scan.scan(repo)
        gaps = self.sc_files(result)
        self.assertIn("Empty-", gaps)
        self.assertIn("Missing-", gaps)


class ReviewRoundFiveTests(unittest.TestCase):
    """Regression tests for the fourth automated review round (24 threads on cf44ef2f) and the untested rules."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alm-r5-")
        self.root = os.path.join(self.tmp, "repo")
        build_clean_yaml_repo(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def gaps(self, result):
        return " ".join("{} {}".format(f["file"], f["evidence"]) for f in result["findings"] if f["rule_id"] == "SCN-001")

    def rules(self, result, rule_id):
        return [f for f in result["findings"] if f["rule_id"] == rule_id]

    def workflow(self, name, body):
        write(self.root, ".github/workflows/" + name, "name: x\non: workflow_dispatch\njobs:\n" + body)

    # ---- the nine rules that had no behavioral test
    def test_connector_canvas_patch_and_binary_app_rules(self):
        repo = os.path.join(self.tmp, "xml")
        xml_solution(repo, "", "App_Patch_1a2b")
        custom = "/providers/Microsoft.PowerApps/apis/shared_cts-5fmyapi-5f0123456789abcdef"
        write(repo, "Other/Customizations.xml", """<ImportExportXml><connectionreferences>
  <connectionreference connectionreferencelogicalname="shared_myapi_8f1e2d">
    <connectorid>{0}</connectorid></connectionreference></connectionreferences>
  <CanvasApps><CanvasApp><Name>cts_app_1a2b3</Name><DisplayName>Orders</DisplayName>
    <ConnectionReferences>{{"c1": {{"id": "{0}", "connectionReferenceLogicalName": "shared_myapi_8f1e2d"}}}}</ConnectionReferences>
  </CanvasApp></CanvasApps></ImportExportXml>""".format(custom))
        write(repo, "Connectors/cts_myapi_openapidefinition.json", {"swagger": "2.0", "info": {"title": "My API"}})
        os.makedirs(os.path.join(repo, "CanvasApps"))
        with zipfile.ZipFile(os.path.join(repo, "CanvasApps", "cts_app_1a2b3_DocumentUri.msapp"), "w") as archive:
            archive.writestr("Controls/1.json", '{"Name": "Screen1"}')
        result = alm_scan.scan(repo)
        found = {f["rule_id"] for f in result["findings"]}
        for rule_id in ("CR-005", "CR-007", "CR-008", "LAY-004", "DPL-014"):
            self.assertIn(rule_id, found)
        self.assertIn("shared_myapi_8f1e2d", [f["evidence"] for f in self.rules(result, "CR-005")])

    def test_missing_component_path_is_reported(self):
        path = os.path.join(self.root, "solutions", "ContosoCore", "solutioncomponents.yml")
        with open(path, encoding="utf-8") as handle:
            write(self.root, "solutions/ContosoCore/solutioncomponents.yml", handle.read() + "  - '@path': /modernflows/gone-flow\n")
        result = alm_scan.scan(self.root)
        self.assertIn("modernflows/gone-flow", [f["evidence"] for f in self.rules(result, "DEP-005")])

    def test_environment_tenant_and_default_environment_identifiers(self):
        hits = alm_scan.classify_string("open https://make.powerapps.com/environments/" + GUID_A + "/solutions then "
                                        "https://login.microsoftonline.com/contoso-corp.onmicrosoft.com/oauth2 in Default-" + GUID_A, "flow")
        rules = [h[0] for h in hits]
        for rule_id in ("URL-003", "URL-008", "STG-004"):
            self.assertIn(rule_id, rules)

    # ---- fixes for the review threads
    def test_child_flow_in_another_solution_stays_critical(self):
        repo = os.path.join(self.tmp, "child")
        xml_solution(repo, "src/App", "App")
        xml_solution(repo, "src/Base", "Base")
        write(repo, "src/App/Workflows/Parent-" + GUID_A.upper() + ".json",
              flow({}, {"Child": {"type": "Workflow", "inputs": {"host": {"workflowReferenceName": GUID_CHILD}}}}))
        write(repo, "src/Base/Workflows/Child-" + GUID_CHILD.upper() + ".json", flow({}, {}))
        result = alm_scan.scan(repo)
        dep = [f for f in self.rules(result, "DEP-004") if f["solution"] == "App"]
        self.assertEqual([f["severity"] for f in dep], ["Critical"])
        self.assertIn("'Base'", dep[0]["detail"])

    def test_line_index_is_compact_and_exact(self):
        text = "".join("line {}\n".format(i) for i in range(100000)) + "end"
        index = alm_scan.LineIndex(text)
        self.assertLess(len(index.marks), 500)
        for offset in (0, 5, 255 * 9, text.index("line 99999"), len(text) - 1, len(text) + 10):
            self.assertEqual(index.line_of(offset), text.count("\n", 0, min(offset, len(text))) + 1, offset)

    def test_unterminated_quoted_yaml_is_a_coverage_gap(self):
        self.assertIsNone(alm_scan.load_yaml_text("a: 'never closed\nb: 1\nc: 2\n"))

    def test_malformed_flow_collections_are_coverage_gaps_not_crashes(self):
        repo = os.path.join(self.tmp, "badflow")
        xml_solution(repo, "", "App")
        data = flow({}, {})
        data["properties"]["connectionReferences"] = ["shared_office365"]
        write(repo, "Workflows/Bad-" + GUID_A.upper() + ".json", data)
        result = alm_scan.scan(repo)
        self.assertIn("connectionReferences is not a mapping", self.gaps(result))

    def test_repeated_values_in_a_flow_are_located_separately(self):
        repo = os.path.join(self.tmp, "lines")
        xml_solution(repo, "", "App")
        uri = "https://api-uat.contoso-corp.com/orders"
        write(repo, "Workflows/F-" + GUID_A.upper() + ".json",
              flow({}, {"A": {"type": "Http", "inputs": {"uri": uri}}, "B": {"type": "Http", "inputs": {"uri": uri}}}))
        result = alm_scan.scan(repo)
        self.assertEqual(len({f["line"] for f in self.rules(result, "URL-005")}), 2)

    def test_every_canvas_entry_is_inspected(self):
        repo = os.path.join(self.tmp, "canvasdup")
        xml_solution(repo, "", "App")
        os.makedirs(os.path.join(repo, "CanvasApps"))
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with zipfile.ZipFile(os.path.join(repo, "CanvasApps", "cts_app_DocumentUri.msapp"), "w") as archive:
                archive.writestr("Controls/1.json", '{"password": "Hunter2Secret99"}')
                archive.writestr("Controls/1.json", '{"Name": "Screen1"}')
                archive.writestr("Controls/2.json", b"\x00\x01binary\x00")
        result = alm_scan.scan(repo)
        self.assertTrue(self.rules(result, "SEC-001"))
        self.assertIn("Controls/2.json", self.gaps(result))

    def test_credentials_in_url_paths_are_not_printed(self):
        hook = "https://contoso.webhook.office.com/webhookb2/" + GUID_A + "/IncomingWebhook/0a1b2c3d4e5f60718293a4b5c6d7e8f9/" + GUID_CHILD
        shown = alm_scan.displayable(hook, {"type": "String"}, "cts_TeamsHook")
        self.assertNotIn("0a1b2c3d4e5f60718293a4b5c6d7e8f9", shown)
        self.assertNotIn("0a1b2c3d4e5f60718293a4b5c6d7e8f9", alm_scan.scrub("posting to " + hook))
        api = alm_scan.displayable("https://api.contoso-corp.com/v1/keys/Zq8vN3kLp2Xr7TbWq9?token=abc123", {"type": "String"}, "cts_Api")
        self.assertNotIn("Zq8vN3kLp2Xr7TbWq9", api)
        self.assertNotIn("abc123", api)
        self.assertEqual(alm_scan.displayable("https://contoso.sharepoint.com/sites/orders", {"type": "String"}, "cts_Site"),
                         "https://contoso.sharepoint.com/sites/orders")

    def test_env_default_evidence_uses_the_safe_formatter(self):
        self.add_component("environmentvariabledefinitions/cts_Cfg")
        write(self.root, "environmentvariabledefinitions/cts_Cfg/environmentvariabledefinition.xml",
              '<environmentvariabledefinition schemaname="cts_Cfg"><defaultvalue>{"endpoint": "https://api-dev.contoso-corp.com", '
              '"auth": "Basic Zm9vOmJhcjEyMzQ1Njc4"}</defaultvalue><type>100000003</type></environmentvariabledefinition>')
        result = alm_scan.scan(self.root)
        self.assertTrue([f for f in self.rules(result, "ENV-002") if f["file"].endswith("cts_Cfg/environmentvariabledefinition.xml")])
        self.assertNotIn("Zm9vOmJhcjEyMzQ1Njc4", json.dumps(result))

    def add_component(self, path):
        manifest = os.path.join(self.root, "solutions", "ContosoCore", "solutioncomponents.yml")
        with open(manifest, encoding="utf-8") as handle:
            write(self.root, "solutions/ContosoCore/solutioncomponents.yml", handle.read() + "  - '@path': /{}\n".format(path))

    def test_settings_files_are_matched_to_imports_by_path(self):
        repo = os.path.join(self.tmp, "twosols")
        os.makedirs(os.path.join(repo, ".git"))
        for name in ("Alpha", "Beta"):
            xml_solution(repo, "src/" + name, name)
            write(repo, "src/{0}/environmentvariabledefinitions/cts_{0}Url/environmentvariabledefinition.xml".format(name),
                  '<environmentvariabledefinition schemaname="cts_{}Url"><type>100000000</type></environmentvariabledefinition>'.format(name))
            write(repo, "deploy/{0}/settings.prod.json".format(name),
                  {"EnvironmentVariables": [{"SchemaName": "cts_{}Url".format(name), "Value": "https://x.contoso-corp.com"}],
                   "ConnectionReferences": []})
        write(repo, "azure-pipelines.yml", """steps:
- task: PowerPlatformImportSolution@2
  inputs:
    SolutionInputFile: out/Alpha_managed.zip
    UseDeploymentSettingsFile: true
    DeploymentSettingsFile: $(System.DefaultWorkingDirectory)/deploy/Alpha/settings.prod.json
- task: PowerPlatformImportSolution@2
  inputs:
    SolutionInputFile: out/Beta_managed.zip
    UseDeploymentSettingsFile: true
    DeploymentSettingsFile: deploy/Beta/settings.prod.json
""")
        result = alm_scan.scan(repo)
        self.assertFalse([f for f in self.rules(result, "CFG-002") if f["severity"] == "Critical"])

    def test_settings_used_through_a_build_artifact_copy(self):
        write(self.root, "deploy/settings.json", {"EnvironmentVariables": [{"SchemaName": "cts_SiteUrl", "Value": ""}],
                                                  "ConnectionReferences": [{"LogicalName": "cts_sharepoint", "ConnectionId": "",
                                                                            "ConnectorId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"}]})
        write(self.root, "azure-pipelines.yml", """steps:
- task: PowerPlatformImportSolution@2
  inputs:
    SolutionInputFile: $(Pipeline.Workspace)/drop/ContosoCore_managed.zip
    UseDeploymentSettingsFile: true
    DeploymentSettingsFile: $(Pipeline.Workspace)/drop/settings.json
""")
        result = alm_scan.scan(self.root)
        self.assertIn(("cts_sharepoint ConnectionId is empty", "Critical"),
                      [(f["evidence"], f["severity"]) for f in self.rules(result, "CFG-003") if f["file"] == "deploy/settings.json"])

    def test_dollar_names_are_variables_only_in_shell(self):
        write(self.root, ".gitlab-ci.yml", "variables:\n  PP_CLIENT_SECRET: $PP_SECRET_FROM_SETTINGS\n  PP_PASSWORD: ${PP_PASSWORD_MASKED}\n"
                                           "deploy:\n  script:\n    - pac solution import --path out/App_managed.zip\n")
        self.workflow("vars.yml", """  deploy:
    environment: test
    runs-on: ubuntu-latest
    steps:
      - uses: microsoft/powerplatform-actions/import-solution@v1
        with:
          client-secret: $Xq8QliteralSecret
          solution-file: out/App_managed.zip
      - run: |
          pac auth create --applicationId x --clientSecret $PAC_SECRET --tenant t
""")
        result = alm_scan.scan(self.root)
        lines = [f["line"] for f in self.rules(result, "DPL-003") if f["file"].endswith("vars.yml")]
        self.assertEqual(lines, [10])
        self.assertFalse([f for f in self.rules(result, "DPL-003") if f["file"].endswith(".gitlab-ci.yml")])

    def test_deployment_protection_is_checked_per_importing_job(self):
        self.workflow("jobs.yml", """  validate:
    environment: test
    runs-on: ubuntu-latest
    steps:
      - run: echo validate
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: microsoft/powerplatform-actions/import-solution@v1
        with:
          solution-file: out/App_managed.zip
          use-deployment-settings-file: true
""")
        result = alm_scan.scan(self.root)
        self.assertTrue([f for f in self.rules(result, "DPL-012") if f["file"].endswith("jobs.yml")])

    def test_non_canonical_zip_entries_are_not_extracted(self):
        path = solution_zip(os.path.join(self.tmp, "pkg", "App_1_0.zip"), "App",
                            extra={"WebResources/../WebResources/a.js": "var a = 1;", "./b.js": "var b = 2;"})
        result = alm_scan.scan(path)
        self.assertFalse(result["complete"])
        self.assertEqual(self.gaps(result).count("non-canonical"), 2)

    def test_markdown_report_escapes_untrusted_names(self):
        self.assertEqual(alm_scan.md("Orders\n# Ready *now*"), "Orders \\# Ready \\*now\\*")
        self.assertEqual(alm_scan.code("a`b\nc"), "`a'b c`")
        repo = os.path.join(self.tmp, "md")
        xml_solution(repo, "", "App")
        path = os.path.join(repo, "Other", "Solution.xml")
        with open(path, encoding="utf-8") as handle:
            text = handle.read().replace("<Version>", '<LocalizedNames><LocalizedName description="Orders&#10;# Verdict: Ready" '
                                                       'languagecode="1033" /></LocalizedNames><Version>')
        write(repo, "Other/Solution.xml", text)
        report = alm_scan.render_markdown(alm_scan.scan(repo))
        self.assertFalse([line for line in report.splitlines() if line.startswith("# Verdict")])

    def test_settings_collections_must_both_be_lists(self):
        write(self.root, "deploy/settings/uat.json", {"EnvironmentVariables": 42, "ConnectionReferences": []})
        result = alm_scan.scan(self.root)
        self.assertIn("uat.json", self.gaps(result))


class ReviewRoundSixTests(unittest.TestCase):
    """Regression tests for the fifth automated review round (11 threads on 115349a5)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alm-r6-")
        self.root = os.path.join(self.tmp, "repo")
        build_clean_yaml_repo(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def rules(self, result, rule_id):
        return [f for f in result["findings"] if f["rule_id"] == rule_id]

    def gaps(self, result):
        return " ".join("{} {}".format(f["file"], f["evidence"]) for f in self.rules(result, "SCN-001"))

    def flow_repo(self, flows):
        repo = os.path.join(self.tmp, "flows")
        xml_solution(repo, "", "App")
        for name, data in flows.items():
            write(repo, "Workflows/" + name, data)
        return repo

    def test_shell_assignment_followed_by_more_lines_does_not_crash(self):
        write(self.root, ".github/workflows/sh.yml", "name: x\non: workflow_dispatch\njobs:\n  go:\n    environment: test\n"
              "    runs-on: ubuntu-latest\n    steps:\n      - run: |\n          export CLIENT_SECRET=$SECRET_REF\n"
              "          pac auth create --applicationId x --clientSecret $CLIENT_SECRET --tenant t\n"
              + "".join("          echo step {}\n".format(i) for i in range(30)))
        result = alm_scan.scan(self.root)
        self.assertFalse([f for f in self.rules(result, "DPL-003") if f["file"].endswith("sh.yml")])

    def test_urls_in_every_finding_hide_opaque_parts(self):
        hook = "https://contoso.webhook.office.com/webhookb2/" + GUID_A + "/IncomingWebhook/0a1b2c3d4e5f60718293a4b5c6d7e8f9/" + GUID_CHILD
        repo = self.flow_repo({"F-" + GUID_A.upper() + ".json": flow({}, {
            "Hook": {"type": "Http", "inputs": {"uri": hook}},
            "Api": {"type": "Http", "inputs": {"uri": "https://api-uat.contoso-corp.com/v1/keys/Zq8vN3kLp2Xr7TbWq9?code=Yt5aLp0Qw"}}})})
        text = json.dumps(alm_scan.scan(repo))
        for token in ("0a1b2c3d4e5f60718293a4b5c6d7e8f9", "Zq8vN3kLp2Xr7TbWq9", "Yt5aLp0Qw"):
            self.assertNotIn(token, text)
        once = alm_scan.scrub("posted to " + hook + " and https://api.contoso-corp.com/v1/keys/Zq8vN3kLp2Xr7TbWq9?code=Yt5aLp0Qw")
        self.assertEqual(alm_scan.scrub(once), once)  # final output is scrubbed again; masking must be stable

    def test_anchor_windows_use_bounded_memory(self):
        import tracemalloc
        value = "password=" * 400000
        tracemalloc.start()
        alm_scan.secret_hits(value)
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        self.assertLess(peak, 8 * 1024 * 1024)

    def test_special_files_are_never_opened(self):
        pipe = write(self.root, "deploy/pipe.json", "{}")
        real = os.lstat

        def fake_lstat(path, *args, **kwargs):
            result = real(path, *args, **kwargs)
            if os.path.basename(str(path)) == "pipe.json":
                return os.stat_result((stat.S_IFIFO | 0o644,) + tuple(result)[1:])
            return result

        with unittest.mock.patch("os.lstat", fake_lstat):
            result = alm_scan.scan(self.root)
        self.assertIn("pipe.json", self.gaps(result))
        self.assertTrue(os.path.exists(pipe))

    def test_flows_with_the_same_id_are_both_checked(self):
        repo = self.flow_repo({"A-" + GUID_A.upper() + ".json": flow({}, {}),
                               "B-" + GUID_A.upper() + ".json": '{"properties": {"definition": {"actions": {"x": {"inputs": '
                                                                '{"password": "Hunter2Secret99"}}}}}}'})
        result = alm_scan.scan(repo)
        self.assertIn("same workflow ID", self.gaps(result))
        self.assertTrue([f for f in self.rules(result, "SEC-001") if "B-" in f["file"]])

    def test_every_repeated_credential_keeps_its_location(self):
        repo = self.flow_repo({"F-" + GUID_A.upper() + ".json": flow({}, {
            "A": {"type": "Http", "inputs": {"uri": "https://a.contoso-corp.com", "authentication": {"password": "Hunter2Secret99"}}},
            "B": {"type": "Http", "inputs": {"uri": "https://b.contoso-corp.com", "authentication": {"password": "Hunter2Secret77"}}},
            "C": {"type": "Http", "inputs": {"uri": "https://c.contoso-corp.com",
                                             "body": '{"client_id": "@{variables(\'id\')}", "client_secret": "Pa55w0rd-Real-42"}'}},
            "D": {"type": "Compose", "inputs": "Server=sql;Password=Zx9Qw8Er7Ty6"},
            "E": {"type": "Http", "inputs": {"uri": "https://e.contoso-corp.com", "authentication": {"password": "Short1x9q"}}},
            "F": {"type": "Http", "inputs": {"uri": "https://f.contoso-corp.com", "body": '{"password": "Short2y8w"}'}}})})
        result = alm_scan.scan(repo)
        sec = self.rules(result, "SEC-001")
        self.assertEqual(len({f["line"] for f in sec}), 6, [(f["line"], f["evidence"]) for f in sec])
        self.assertEqual(len(sec), 6)

    def test_unrelated_tool_words_do_not_hide_empty_imported_settings(self):
        write(self.root, "deploy/settings.json", {"EnvironmentVariables": [{"SchemaName": "cts_SiteUrl", "Value": ""}],
                                                  "ConnectionReferences": [{"LogicalName": "cts_sharepoint", "ConnectionId": "",
                                                                            "ConnectorId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"}]})
        write(self.root, "azure-pipelines.yml", """steps:
- script: jq --version
- task: PowerPlatformImportSolution@2
  inputs:
    SolutionInputFile: out/ContosoCore_managed.zip
    UseDeploymentSettingsFile: true
    DeploymentSettingsFile: deploy/settings.json
""")
        result = alm_scan.scan(self.root)
        self.assertIn("Critical", [f["severity"] for f in self.rules(result, "CFG-003") if f["file"] == "deploy/settings.json"])
        self.assertTrue(alm_scan.substituted_before({"file": "p.yml", "text": "steps:\n- task: qetza.replacetokens@5\n  inputs:\n"
                                                     "    targetFiles: '**/settings.json'\n- task: PowerPlatformImportSolution@2\n"},
                                                    "deploy/settings.json", 4))

    def test_linked_root_manifest_is_not_a_solution(self):
        folder = os.path.join(self.tmp, "extracted")
        write(folder, "solution.xml", "<ImportExportXml/>")
        write(folder, "customizations.xml", "<ImportExportXml/>")
        real = os.path.islink
        with unittest.mock.patch("os.path.islink", lambda p: os.path.basename(p) == "solution.xml" or real(p)):
            self.assertIsNone(alm_scan.discover_zip_layout(folder))

    def test_templated_secret_variable_values_are_not_secrets(self):
        manifest = os.path.join(self.root, "solutions", "ContosoCore", "solutioncomponents.yml")
        with open(manifest, encoding="utf-8") as handle:
            write(self.root, "solutions/ContosoCore/solutioncomponents.yml", handle.read() + "  - '@path': /environmentvariabledefinitions/cts_Pwd\n")
        write(self.root, "environmentvariabledefinitions/cts_Pwd/environmentvariabledefinition.xml",
              '<environmentvariabledefinition schemaname="cts_Pwd"><defaultvalue>#{ApiSecret}#</defaultvalue>'
              '<type>100000005</type></environmentvariabledefinition>')
        result = alm_scan.scan(self.root)
        self.assertFalse(self.rules(result, "ENV-005"))


class ReviewRoundSevenTests(unittest.TestCase):
    """Regression tests for the sixth automated review round (14 threads on 17ed2ad5)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alm-r7-")
        self.root = os.path.join(self.tmp, "repo")
        build_clean_yaml_repo(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def rules(self, result, rule_id):
        return [f for f in result["findings"] if f["rule_id"] == rule_id]

    def gaps(self, result):
        return " ".join("{} {}".format(f["file"], f["evidence"]) for f in self.rules(result, "SCN-001"))

    def add_component(self, path):
        manifest = os.path.join(self.root, "solutions", "ContosoCore", "solutioncomponents.yml")
        with open(manifest, encoding="utf-8") as handle:
            write(self.root, "solutions/ContosoCore/solutioncomponents.yml", handle.read() + "  - '@path': /{}\n".format(path))

    def test_dollar_values_are_literal_in_solution_content(self):
        url = "https://svc:$Pr0dSecret9@api.contoso-corp.com/orders"
        self.assertIn("SEC-001", [h[0] for h in alm_scan.classify_string(url, "flow")])
        self.assertNotIn("$Pr0dSecret9", alm_scan.scrub(url))
        self.assertTrue(alm_scan.secret_hits('{"password": "$Abc123Literal"}', expand=False))
        self.assertFalse(alm_scan.secret_hits(url))  # pipelines and scripts: $name is a variable

    def test_guid_shaped_credentials_are_reported(self):
        self.assertTrue(alm_scan.secret_hits('{"apiKey": "' + GUID_A + '"}'))

    def test_credential_values_are_not_reported_as_other_evidence(self):
        repo = os.path.join(self.tmp, "mail")
        xml_solution(repo, "", "App")
        write(repo, "Workflows/F-" + GUID_A.upper() + ".json", flow({}, {"A": {"type": "Http", "inputs": {
            "uri": "https://a.contoso-corp.com", "authentication": {"username": "svc", "password": "ops.admin@contoso-corp.com"}}}}))
        result = alm_scan.scan(repo)
        self.assertTrue(self.rules(result, "SEC-001"))
        self.assertNotIn("ops.admin@contoso-corp.com", json.dumps(result))
        hits = alm_scan.classify_string('var c = {"password": "ops.admin@contoso-corp.com"};', "canvas")
        self.assertEqual([h[0] for h in hits], ["SEC-001"])

    def test_missing_component_list_is_a_coverage_gap(self):
        write(self.root, "solutions/Other/solution.yml", "ImportExportXml:\n  SolutionManifest:\n    UniqueName: Other\n    Version: 1.0.0.1\n"
                                                         "    Managed: 0\n    Publisher:\n      UniqueName: contoso\n")
        os.remove(os.path.join(self.root, "solutions", "ContosoCore", "solutioncomponents.yml"))
        result = alm_scan.scan(self.root)
        self.assertFalse(result["complete"])
        self.assertIn("solutioncomponents.yml is missing", self.gaps(result))
        core = next(s for s in result["solutions"] if s["name"] == "ContosoCore")
        self.assertEqual(core["cloud_flows"], [])  # other solutions' components are not attributed to it

    def test_canvas_metadata_is_checked_for_credentials(self):
        self.add_component("canvasapps/cts_orders")
        write(self.root, "canvasapps/cts_orders/canvasapp.yml",
              "CanvasApp:\n  Name: cts_orders\n  DisplayName: Orders\n  ConnectionReferences: '{\"c\": {\"id\": "
              "\"/providers/microsoft.powerapps/apis/shared_sql\", \"password\": \"Hunter2Secret99\"}}'\n")
        result = alm_scan.scan(self.root)
        self.assertTrue([f for f in self.rules(result, "SEC-001") if f["file"].endswith("canvasapp.yml")])

    def test_connection_reference_lines_are_resolved_once(self):
        repo = os.path.join(self.tmp, "refs")
        xml_solution(repo, "", "App")
        refs = "".join('<connectionreference connectionreferencelogicalname="shared_r{0}_x">\n<connectorid>'
                       '/providers/Microsoft.PowerApps/apis/shared_sql</connectorid></connectionreference>\n'.format(i) for i in range(3000))
        write(repo, "Other/Customizations.xml", "<ImportExportXml><connectionreferences>\n" + refs + "</connectionreferences></ImportExportXml>")
        start = time.time()
        result = alm_scan.scan(repo)
        self.assertLess(time.time() - start, 30)
        lines = {f["evidence"].split(" ")[0]: f["line"] for f in self.rules(result, "CR-003") if f["evidence"]}
        self.assertEqual(lines.get("shared_r0_x"), 2)

    def test_untrusted_metadata_is_scrubbed_in_output(self):
        repo = os.path.join(self.tmp, "meta")
        xml_solution(repo, "", "App")
        path = os.path.join(repo, "Other", "Solution.xml")
        with open(path, encoding="utf-8") as handle:
            text = handle.read().replace("<Version>", '<LocalizedNames><LocalizedName description="Orders password=Hunter2Secret99" '
                                                       'languagecode="1033" /></LocalizedNames><Version>')
        write(repo, "Other/Solution.xml", text.replace("<UniqueName>contoso</UniqueName>", "<UniqueName>pwd=Zx9Qw8Er7Ty6</UniqueName>"))
        output = json.dumps(alm_scan.scan(repo))
        self.assertNotIn("Hunter2Secret99", output)
        self.assertNotIn("Zx9Qw8Er7Ty6", output)

    def test_oversized_central_directory_is_rejected_before_loading(self):
        folder = os.path.join(self.tmp, "exports")
        solution_zip(os.path.join(folder, "App_1_0_managed.zip"), "App")
        bomb = solution_zip(os.path.join(folder, "Big_1_0_managed.zip"), "Big")
        with open(bomb, "rb") as handle:
            data = bytearray(handle.read())
        eocd = data.rfind(b"PK\x05\x06")
        data[eocd + 12:eocd + 16] = (0x7FFFFFFF).to_bytes(4, "little")  # declared member-list size
        with open(bomb, "wb") as handle:
            handle.write(bytes(data))
        with self.assertRaises(zipfile.LargeZipFile):
            alm_scan.open_zip(bomb)
        result = alm_scan.scan(folder)
        self.assertIn("Big_1_0_managed.zip", self.gaps(result))

    def test_settings_requirement_follows_the_imported_solution(self):
        repo = os.path.join(self.tmp, "mixed")
        os.makedirs(os.path.join(repo, ".git"))
        xml_solution(repo, "src/App", "App")
        write(repo, "src/App/environmentvariabledefinitions/cts_Url/environmentvariabledefinition.xml",
              '<environmentvariabledefinition schemaname="cts_Url"><type>100000000</type></environmentvariabledefinition>')
        xml_solution(repo, "src/Lib", "Lib")
        write(repo, "azure-pipelines.yml", "steps:\n- task: PowerPlatformImportSolution@2\n  inputs:\n    SolutionInputFile: out/Lib_managed.zip\n"
                                          "- task: PowerPlatformImportSolution@2\n  inputs:\n    SolutionInputFile: out/App_managed.zip\n")
        result = alm_scan.scan(repo)
        self.assertEqual([f["line"] for f in self.rules(result, "DPL-002")], [5])


class ReviewRoundEightTests(unittest.TestCase):
    """Regression tests for the seventh automated review round (10 threads on e61e77e5)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alm-r8-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def gaps(self, result):
        return " ".join("{} {}".format(f["file"], f["evidence"]) for f in result["findings"] if f["rule_id"] == "SCN-001")

    def test_apostrophes_and_dollar_signs_in_credentials_are_redacted(self):
        url = "https://svc:Pa'ss0rd99x@api.contoso-corp.com/orders"
        self.assertTrue(alm_scan.secret_hits(url))
        self.assertNotIn("ss0rd99x", alm_scan.displayable(url, {"type": "String"}, "cts_Url"))
        self.assertNotIn("ss0rd99x", alm_scan.scrub("calls " + url))
        self.assertNotIn("Hunter2Secret99", alm_scan.scrub("Sync flow password=$Hunter2Secret99"))
        for assembled in ("@{concat('https://',variables('user'),':',variables('pwd'),'@',variables('host'),'/api')}",
                          "var u='https://'+e.user+':'+e.pass+'@'+e.host;"):
            self.assertFalse([h for h in alm_scan.classify_string(assembled, "flow") if h[0] == "SEC-001"], assembled)

    def test_bot_tokens_with_colons_are_masked(self):
        token = "Zq8vN3kLp2" + "Xr7TbWq9Yt5aLp0Qw"  # fake, assembled so secret scanners do not see a token literal
        url = "https://api.example-bot.test/bot123456789:" + token + "/sendMessage"
        self.assertNotIn(token, alm_scan.displayable(url, {"type": "String"}, "cts_Bot"))

    def test_member_records_are_counted_not_trusted(self):
        path = solution_zip(os.path.join(self.tmp, "App_1_0.zip"), "App", extra={"a.js": "1", "b.js": "2", "c.js": "3"})
        with open(path, "rb") as handle:
            data = bytearray(handle.read())
        eocd = data.rfind(b"PK\x05\x06")
        data[eocd + 8:eocd + 12] = (1).to_bytes(2, "little") * 2  # declare a single member
        with open(path, "wb") as handle:
            handle.write(bytes(data))
        with unittest.mock.patch.object(alm_scan, "MAX_ZIP_ENTRIES", 3):
            with self.assertRaises(zipfile.LargeZipFile):
                alm_scan.open_zip(path)

    def test_partial_unpacked_solution_is_a_coverage_gap(self):
        repo = os.path.join(self.tmp, "partial")
        xml_solution(repo, "src/App", "App")
        write(repo, "src/Broken/Other/Solution.xml", "<ImportExportXml/>")
        result = alm_scan.scan(repo)
        self.assertFalse(result["complete"])
        self.assertIn("lacks Customizations.xml", self.gaps(result))

    def test_every_duplicate_environment_value_is_checked(self):
        root = os.path.join(self.tmp, "repo")
        build_clean_yaml_repo(root)
        write(root, "environmentvariabledefinitions/cts_SiteUrl/environmentvariablevalues.json", {"environmentvariablevalues": {
            "environmentvariablevalue": [{"@schemaname": "cts_SiteUrl", "value": "https://contoso.sharepoint.com/sites/a"},
                                         {"@schemaname": "cts_SiteUrl", "value": "Server=sql;Password=Zx9Qw8Er7Ty6"}]}})
        result = alm_scan.scan(root)
        self.assertIn("several different current values", self.gaps(result))
        self.assertTrue([f for f in result["findings"] if f["rule_id"] == "SEC-001" and "environmentvariablevalues" in f["file"]])
        self.assertNotIn("Zx9Qw8Er7Ty6", json.dumps(result))

    def test_malformed_nested_flow_structures_do_not_abort_the_scan(self):
        repo = os.path.join(self.tmp, "hostlist")
        xml_solution(repo, "", "App")
        write(repo, "Workflows/F-" + GUID_A.upper() + ".json", flow({}, {"A": {"type": "OpenApiConnection", "inputs": {
            "host": ["unexpected"], "parameters": {"site": "https://api-uat.contoso-corp.com/x"}}}}))
        with unittest.mock.patch.object(alm_scan, "flow_action_info", side_effect=AttributeError("boom")):
            result = alm_scan.scan(repo)
        self.assertIn("unexpected structure", self.gaps(result))
        self.assertTrue(alm_scan.scan(repo)["complete"])

    def test_no_solution_is_never_a_complete_review(self):
        empty = os.path.join(self.tmp, "empty")
        os.makedirs(empty)
        result = alm_scan.scan(empty)
        self.assertFalse(result["complete"])
        with redirect_stdout(io.StringIO()), unittest.mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(alm_scan.main([empty, "--fail-on", "warning"]), 1)


class ReviewRoundNineTests(unittest.TestCase):
    """Regression tests for the eighth automated review round (12 threads on d3caa2dc)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alm-r9-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_token_only_userinfo_is_masked(self):
        url = "https://" + "gh" + "p_" + "abcdefghijklmnop" + "qrstuvwxyz0123456789@github.com/org/repo"  # fake token shape
        self.assertNotIn("abcdefghijklmnop", alm_scan.displayable(url, {"type": "String"}, "cts_Repo"))
        self.assertNotIn("Tok3nValue99", alm_scan.scrub("clone https://Tok3nValue99@git.contoso-corp.com/x.git"))

    def test_short_credentials_are_reported(self):
        for text in ('{"password": "abc"}', "{'apiKey': 'k1'}", '{"client_secret": "z"}'):
            self.assertTrue(alm_scan.secret_hits(text), text)
        self.assertFalse(alm_scan.secret_hits('{"lbl_password": "Password:"}'))
        self.assertFalse(alm_scan.secret_hits('{"apiKey": " ", "pwd": "/"}'))

    def test_component_subfolders_named_like_build_output_are_scanned(self):
        repo = os.path.join(self.tmp, "web")
        xml_solution(repo, "", "App")
        write(repo, "WebResources/new_/node_modules/lib/config.js", 'var c = {"apiKey": "Zq8vN3kLp2Xr7"};')
        write(repo, "WebResources/new_/bin/settings.js", 'var d = {"password": "Hunter2Secret99"};')
        write(repo, "node_modules/tool/index.js", 'var e = {"password": "NotSolutionContent1"};')
        files = sorted(f["file"] for f in alm_scan.scan(repo)["findings"] if f["rule_id"] == "SEC-001")
        self.assertEqual(files, ["WebResources/new_/bin/settings.js", "WebResources/new_/node_modules/lib/config.js"])

    def test_scheme_less_values_with_paths_are_hidden(self):
        shown = alm_scan.displayable("hooks." + "slack.com/services/" + "T0000/B0000/" + "X" * 24, {"type": "String"}, "cts_Hook")
        self.assertNotIn("XXXXXXXXXXXXXXXXXXXXXXXX", shown)
        self.assertEqual(alm_scan.displayable("contoso.sharepoint.com", {"type": "String"}, "cts_Host"), "contoso.sharepoint.com")

    def test_env_default_detail_lists_rules_not_values(self):
        root = os.path.join(self.tmp, "repo")
        build_clean_yaml_repo(root)
        manifest = os.path.join(root, "solutions", "ContosoCore", "solutioncomponents.yml")
        with open(manifest, encoding="utf-8") as handle:
            write(root, "solutions/ContosoCore/solutioncomponents.yml", handle.read() + "  - '@path': /environmentvariabledefinitions/cts_ApiKey\n")
        write(root, "environmentvariabledefinitions/cts_ApiKey/environmentvariabledefinition.xml",
              '<environmentvariabledefinition schemaname="cts_ApiKey"><defaultvalue>' + ENV_KEY_GUID +
              '</defaultvalue><type>100000000</type></environmentvariabledefinition>')
        result = alm_scan.scan(root)
        self.assertTrue([f for f in result["findings"] if f["rule_id"] == "ENV-002" and "cts_ApiKey" in f["file"]])
        self.assertNotIn(ENV_KEY_GUID, json.dumps(result))

    def test_many_auth_commands_on_one_line_stay_fast(self):
        start = time.time()
        line = "pac auth create " * 20000 + "x" * 100000
        self.assertEqual(list(alm_scan.auth_cli_secrets(line)), [])
        self.assertLess(time.time() - start, 3)
        found = [m.group(2) for m in alm_scan.auth_cli_secrets("pac auth create --url u --clientSecret S3cretValue && pac auth create -p P4ss")]
        self.assertEqual(found, ["S3cretValue", "P4ss"])


class CatalogTests(unittest.TestCase):
    def test_catalog_documents_every_rule(self):
        with open(os.path.join(SKILL, "references", "rule-catalog.md"), encoding="utf-8") as handle:
            text = handle.read()
        documented = set(re.findall(r"^\| ([A-Z]{2,3}-\d{3}) \|", text, re.M))
        self.assertEqual(documented, set(alm_scan.RULES))

    def test_rules_have_complete_metadata(self):
        for rule_id, rule in alm_scan.RULES.items():
            self.assertIn(rule["severity"], alm_scan.SEVERITY_ORDER, rule_id)
            for key in ("category", "title", "why", "fix", "reference"):
                self.assertTrue(rule[key], "{} missing {}".format(rule_id, key))
            self.assertTrue(rule["reference"].startswith("https://learn.microsoft.com/"), rule_id)


if __name__ == "__main__":
    unittest.main()
