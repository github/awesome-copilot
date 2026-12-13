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

test("parses quote-aware multiline flow values at trigger, dispatch, inputs, and input levels", () => {
    const atTrigger = parseDispatch(`
on: {push: {},
     workflow_dispatch: {
       inputs: {
         target: {type: choice, options: ["us,east", "west}"]}
       }
     }}
`);
    assert.deepEqual(atTrigger.inputs[0].options, ["us,east", "west}"]);

    const atDispatch = parseDispatch(`
on:
  workflow_dispatch: {inputs: {
    target: {type: string, description: "line, with comma"}
  }}
`);
    assert.equal(atDispatch.inputs[0].description, "line, with comma");

    const atInputs = parseDispatch(`
on:
  workflow_dispatch:
    inputs: {
      target: {
        type: choice,
        options: ["east", "west"]
      }
    }
`);
    assert.deepEqual(atInputs.inputs[0].options, ["east", "west"]);

    const atInput = parseDispatch(`
on:
  workflow_dispatch:
    inputs:
      target: {
        type: choice,
        options: ["east,1", "west"]
      }
`);
    assert.deepEqual(atInput.inputs[0].options, ["east,1", "west"]);
});

test("supports indentationless workflow trigger sequences", () => {
    assert.deepEqual(parseDispatch(`
on:
- push
- workflow_dispatch
`), { inputs: [] });
});

test("decodes double-quoted YAML separately from single-quoted scalars", () => {
    const dispatch = parseDispatch(String.raw`
on:
  workflow_dispatch:
    inputs:
      config:
        type: string
        default: "{\"message\":\"hello\\nworld\",\"path\":\"C:\\\\tmp\"}"
      literal:
        type: string
        default: 'it''s \n literal'
`);
    assert.equal(dispatch.inputs[0].default, String.raw`{"message":"hello\nworld","path":"C:\\tmp"}`);
    assert.equal(dispatch.inputs[1].default, "it's \\n literal");
});

test("recognizes YAML boolean spellings case-insensitively after quoted strings", () => {
    const dispatch = parseDispatch(`
on:
  workflow_dispatch:
    inputs:
      required_true:
        required: True
        default: TRUE
      false_default:
        default: False
      quoted:
        required: 'True'
        default: "FALSE"
`);
    assert.equal(dispatch.inputs[0].required, true);
    assert.equal(dispatch.inputs[0].default, true);
    assert.equal(dispatch.inputs[1].default, false);
    assert.equal(dispatch.inputs[2].required, false);
    assert.equal(dispatch.inputs[2].default, "FALSE");
});

test("parses mixed block and flow mappings at dispatch, inputs, and input levels", () => {
    const atDispatch = parseDispatch(`
on:
  workflow_dispatch: {inputs: {target: {type: string, required: true}}}
`);
    assert.deepEqual(atDispatch.inputs.map(({ name, required }) => ({ name, required })), [
        { name: "target", required: true },
    ]);

    const atInputs = parseDispatch(`
on:
  workflow_dispatch:
    inputs: {target: {type: choice, default: east, options: [east, west]}}
`);
    assert.deepEqual(atInputs.inputs[0].options, ["east", "west"]);
    assert.equal(atInputs.inputs[0].default, "east");

    const atInput = parseDispatch(`
on:
  workflow_dispatch:
    inputs:
      target: {type: choice, required: true, options: ['us,east', west]}
`);
    assert.equal(atInput.inputs[0].required, true);
    assert.deepEqual(atInput.inputs[0].options, ["us,east", "west"]);
});

test("does not catastrophically backtrack on colonless block lines", () => {
    const pathological = `a${" ".repeat(50_000)}b`;
    const dispatch = parseDispatch(`on:\n  workflow_dispatch:\n    inputs:\n      target:\n        ${pathological}\n`);
    assert.deepEqual(dispatch.inputs.length, 1);
});

test("multiline flow input properties are not overwritten by interior block lines", () => {
    const dispatch = parseDispatch(`
on:
  workflow_dispatch:
    inputs:
      target: {
        type: choice,
        required: true,
        default: east,
        description: "Target, region",
        options: ["east", "west"]
      }
      retry:
        type: boolean
        default: false
`);
    assert.deepEqual(dispatch.inputs[0], {
        name: "target",
        type: "choice",
        required: true,
        description: "Target, region",
        default: "east",
        options: ["east", "west"],
    });
    assert.equal(dispatch.inputs[1].name, "retry");
});

test("trigger sequences use only direct decoded items", () => {
    assert.deepEqual(parseDispatch(`
on:
  - push
  - 'workflow_dispatch'
`), { inputs: [] });
    assert.equal(parseDispatch(`
on:
  push:
    branches:
      - workflow_dispatch
`), null);
    assert.equal(parseDispatch(`
on:
  - push
    branches:
      - workflow_dispatch
`), null);
});

test("decodes literal and folded workflow input defaults with chomping", () => {
    const dispatch = parseDispatch(`
on:
  workflow_dispatch:
    inputs:
      literal:
        default: |-
          {
            "key": "value # retained"
          }
      folded:
        default: >-
          first line
          second line
      folded_paragraph:
        default: >-
          first

          second
      clipped:
        default: |
          one line
      paragraph:
        default: |-
          first

          second
`);
    assert.equal(dispatch.inputs[0].default, '{\n  "key": "value # retained"\n}');
    assert.equal(dispatch.inputs[1].default, "first line second line");
    assert.equal(dispatch.inputs[2].default, "first\nsecond");
    assert.equal(dispatch.inputs[3].default, "one line\n");
    assert.equal(dispatch.inputs[4].default, "first\n\nsecond");
});

test("keep-chomping preserves final and trailing blank lines before a key and at EOF", () => {
    const beforeKey = parseDispatch(`
on:
  workflow_dispatch:
    inputs:
      literal:
        default: |+
          hello

        type: string
      folded:
        default: >+
          first
          second

        type: string
`);
    assert.equal(beforeKey.inputs[0].default, "hello\n\n");
    assert.equal(beforeKey.inputs[1].default, "first second\n\n");

    const atEof = parseDispatch(`on:
  workflow_dispatch:
    inputs:
      literal:
        default: |+
          hello

`);
    assert.equal(atEof.inputs[0].default, "hello\n\n");
});
