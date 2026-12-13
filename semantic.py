"""Offline CPU encoder for the pinned x64 llama.cpp b13171 ABI only."""
import ctypes as c
from functools import lru_cache
import math
import os
import threading

P,I,B,S = c.c_void_p,c.c_int32,c.c_bool,c.c_char_p


class ModelParams(c.Structure):
    _fields_=[("devices",P),("overrides",P),("gpu_layers",I),("modes",I*4),
              ("pointers",P*4),("flags",B*6)]


class ContextParams(c.Structure):
    _fields_=[("ctx",I),("batch",I),("ubatch",I),("seq",I*4),
              ("threads",I),("batch_threads",I),("types",I*2),("pool",I),
              ("settings",I*9),("callbacks",P*2),("kv",I*2),("cache",P),("share",c.c_float),
              ("abort",P*2),("embeddings",B),("flags",B*5),("tail",P*3)]


class Batch(c.Structure):
    _fields_=[("size",I),("columns",P*6)]


class Encoder:
    def __init__(self,folder):
        self.lock=threading.Lock()
        self.folder=os.add_dll_directory(str(folder))
        self.ggml=c.CDLL(str(folder/"ggml.dll"))
        self.ggml.ggml_backend_load_all_from_path.argtypes=[S]
        self.ggml.ggml_backend_load_all_from_path(str(folder).encode())
        lib=c.CDLL(str(folder/"llama.dll"))
        def fn(name,result,*args):
            f=getattr(lib,"llama_"+name)
            f.argtypes=args
            f.restype=result
            return f
        fn("backend_init",None)()
        params=fn("model_default_params",ModelParams)()
        params.gpu_layers=0
        self.model=fn("model_load_from_file",P,S,ModelParams)(str(folder/"nomic.gguf").encode(),params)
        if not self.model or fn("model_n_embd_out",I,P)(self.model)!=768:
            raise RuntimeError("unexpected encoder")
        self.vocab=fn("model_get_vocab",P,P)(self.model)
        cp=fn("context_default_params",ContextParams)()
        cp.ctx=cp.batch=cp.ubatch=512
        cp.threads=cp.batch_threads=2
        cp.pool=1
        cp.embeddings=True
        self.ctx=fn("init_from_model",P,P,ContextParams)(self.model,cp)
        if not self.ctx:
            raise RuntimeError("cannot initialize encoder")
        self.tokenize=fn("tokenize",I,P,S,I,P,I,B,B)
        self.batch=fn("batch_get_one",Batch,P,I)
        self.encode=fn("encode",I,P,Batch)
        self.vector=fn("get_embeddings_seq",c.POINTER(c.c_float),P,I)
        self.free=fn("free",None,P)
        self.release=fn("model_free",None,P)
        self.cached=lru_cache(maxsize=512)(self._embed)

    def close(self):
        with self.lock:
            self.cached.cache_clear()
            if self.ctx:
                self.free(self.ctx)
                self.release(self.model)
                self.ctx=None
                self.folder.close()

    def __call__(self,text,query=False):
        with self.lock:
            if not self.ctx:
                raise RuntimeError("encoder closed")
            return self.cached(("search_query: " if query else "search_document: ")+text[:1900])

    def _embed(self,text):
        tokens=(I*512)()
        while True:
            raw=text.encode()
            n=self.tokenize(self.vocab,raw,len(raw),tokens,512,True,False)
            if n>0:
                break
            if len(text)<32:
                raise ValueError("tokenization failed")
            text=text[:len(text)*3//4]
        if self.encode(self.ctx,self.batch(tokens,n)):
            raise RuntimeError("encoding failed")
        ptr=self.vector(self.ctx,0)
        if not ptr:
            raise RuntimeError("no pooled output")
        values=ptr[:768]
        norm=math.hypot(*values)
        if not norm or not math.isfinite(norm):
            raise ValueError("invalid embedding")
        return tuple(x/norm for x in values)
