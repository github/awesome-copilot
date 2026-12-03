import assert from "node:assert/strict";
import test from "node:test";
import { parseDispatch } from "./yaml-dispatch.mjs";

test("parses block workflow_dispatch inputs", () => {
    const dispatch = parseDispatch(`
on:
  workflow_dispatch:
    inputs:
      environment:
        description: Target environment
        type: choice
        required: true
        default: staging
        options:
          - staging
          - production
      dry_run:
        type: boolean
        default: false
`);
    assert.equal(dispatch.inputs.length, 2);
    assert.deepEqual(dispatch.inputs[0].options, ["staging", "production"]);
    assert.equal(dispatch.inputs[0].required, true);
    assert.equal(dispatch.inputs[1].default, false);
});

test("preserves commas in quoted flow options", () => {
    const dispatch = parseDispatch(`
on:
  workflow_dispatch:
    inputs:
      region:
        type: choice
        options: ['us,east', "us,west"]
`);
    assert.deepEqual(dispatch.inputs[0].options, ["us,east", "us,west"]);
});

test("supports indentationless option sequences", () => {
    const dispatch = parseDispatch(`
on:
  workflow_dispatch:
    inputs:
      region:
        type: choice
        options:
        - east
        - west
`);
    assert.deepEqual(dispatch.inputs[0].options, ["east", "west"]);
});

test("parses workflow_dispatch inputs from flow mappings", () => {
    const dispatch = parseDispatch(
        "on: {push: {}, workflow_dispatch: {inputs: {target: {type: string, required: true, options: [east, west]}}}}"
    );
    assert.equal(dispatch.inputs.length, 1);
    assert.equal(dispatch.inputs[0].name, "target");
    assert.equal(dispatch.inputs[0].required, true);
    assert.deepEqual(dispatch.inputs[0].options, ["east", "west"]);
});

test("recognizes input-free flow triggers without treating them as dispatchable mappings", () => {
    assert.deepEqual(parseDispatch("on: [push, workflow_dispatch]"), { inputs: [] });
    assert.equal(parseDispatch("on: {push: {}}"), null);
});
