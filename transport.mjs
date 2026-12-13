// Lab-only entry point for a copy of the pinned Letta Code bundle.
import fsBridge from 'node:fs';
import pathBridge from 'node:path';
import {setTimeout as pauseBridge} from 'node:timers/promises';
import * as rulesBridge from './dist/memory-constraints.js';

init_backend();
init_memory_scanner();
configureBackendMode("local");
disableLocalBackendMemfsForProcess();
if (!isLocalBackendEnabled()) throw Error('Expected local backend');
const backendBridge = getBackend();
const idFileBridge = 'state/agent-id';
const agentBridge = fsBridge.existsSync(idFileBridge)
  ? await backendBridge.retrieveAgent(fsBridge.readFileSync(idFileBridge,'utf8'))
  : await backendBridge.createAgent({name:'Jarvis Offline'});
if (!/^agent-local-[a-f0-9-]+$/.test(agentBridge.id)) throw Error('Expected a local agent');
fsBridge.writeFileSync(idFileBridge,agentBridge.id);
const dirBridge = getLocalBackendMemoryFilesystemRoot(agentBridge.id);
if (dirBridge !== pathBridge.resolve('state/letta/local/memfs',agentBridge.id,'memory'))
  throw Error('Unexpected memory directory');
fsBridge.mkdirSync(dirBridge,{recursive:true});
const allowedBridge = /^(facts|archives)\/(fact|turn)-[a-f0-9-]+\.md$/;

function executeBridge(req) {
  if (req.type === 'list_memory') {
    const entries = getFileNodes(scanMemoryFilesystem(dirBridge))
      .map(n=>n.relativePath.replaceAll('\\','/')).filter(p=>allowedBridge.test(p))
      .map(relative_path=>({relative_path,content:readFileContent(pathBridge.join(dirBridge,relative_path))}));
    return {entries};
  }
  if (!allowedBridge.test(req.path)) throw Error('Invalid memory path');
  const dest = pathBridge.join(dirBridge,req.path);
  if (req.type === 'read_memory_file') return {content:fsBridge.readFileSync(dest,'utf8')};
  if (req.type !== 'write_memory_file') throw Error('Invalid operation');
  const errors = rulesBridge.validateMemoryFileFrontmatter({...req,format:'memfs-v2'});
  if (errors.length || req.content.length > rulesBridge.DEFAULT_MEMORY_CONSTRAINTS_CONFIG.maxFileCharacters)
    throw Error('Invalid memory document: '+errors.join(','));
  fsBridge.mkdirSync(pathBridge.dirname(dest),{recursive:true});
  fsBridge.writeFileSync(dest+'.tmp',req.content);
  fsBridge.renameSync(dest+'.tmp',dest);
  return {success:true};
}

console.log('JARVIS_READY');
let lastBridge = '';
for (;;) {
  await pauseBridge(15);
  if (!fsBridge.existsSync('state/request.json')) continue;
  const raw = fsBridge.readFileSync('state/request.json','utf8');
  if (!raw || raw === lastBridge) continue;
  lastBridge = raw;
  if (raw === 'stop') process.exit(0);
  const req = JSON.parse(raw);
  let response;
  try { response = executeBridge(req); }
  catch (e) { response = {error:e.message}; }
  console.log('JARVIS_FRAME '+JSON.stringify({id:req.id,...response}));
}
