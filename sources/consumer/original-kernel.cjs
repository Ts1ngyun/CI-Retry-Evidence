/* Run only the two inspected, side-effect-free functions from the pinned source. */
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, 'analyze-source.mjs.txt'), 'utf8');
if (crypto.createHash('sha256').update(source).digest('hex') !==
    'a42c9966b9d7a539b8cdcf34a47ae3f1bc5792b1d71d7f9928adb434f905a14b')
    throw new Error('upstream source changed');
const functions = [
    source.slice(source.indexOf('function classify('),source.indexOf('function stripAnsi(')),
    source.slice(source.indexOf('function detectFlakes('),source.indexOf('async function analyzeFlake('))
].join('\n');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const scope = vm.createContext({ payload }, { codeGeneration: { strings: false, wasm: false } });
const harness = `
for (const run of payload)
    for (const entry of Object.values(run.tests))
        if (entry.raw) entry.status = classify(entry.raw);
JSON.stringify(detectFlakes(payload).map(f => ({
    title:f.title,file:f.file,line:f.line,id:f.id,pass:f.numPasses,fail:f.numFails,
    history:f.runs.map(r => [r.pipelineNumber,r.status])
})))`;
process.stdout.write(vm.runInContext(functions + harness, scope, { timeout: 15000 }));
