"""Direct llama.cpp C API for the shipped Windows x64 build a1798caa4."""
from pathlib import Path
import os, ctypes as c, struct, sys
from compression import zstd

BASE=Path(__file__).resolve().parent
BIN=BASE/'engine'
dll_dir=os.add_dll_directory(str(BIN))
g=c.CDLL(str(BIN/'ggml-base.dll'))
backend=c.CDLL(str(BIN/'ggml.dll'))
ll=c.CDLL(str(BIN/'llama.dll'))
P=c.c_void_p
I=c.c_int
S=c.c_char_p
Z=c.c_size_t
class Read(c.Structure):
    _fields_=[('no_alloc',c.c_bool),('ctx',P)]
def fn(d,name,r,*args):
    f=getattr(d,name)
    f.argtypes=args
    f.restype=r
    return f

def layout(raw,step):
    return raw if step==1 else b''.join(raw[k::step] for k in range(step))

def restore(buf,step):
    if step==1:return buf
    if step not in (144,210) or len(buf)%step:raise ValueError('invalid tensor layout')
    n=len(buf)//step
    out=bytearray(len(buf))
    for i in range(step):out[i::step]=buf[i*n:(i+1)*n]
    return bytes(out)

def pack(source,dest,level=5):
    meta=fn(g,'gguf_init_from_file',P,S,Read)(os.fsencode(source),Read(True,None))
    assert meta
    data=fn(g,'gguf_get_data_offset',Z,P)(meta)
    count=fn(g,'gguf_get_n_tensors',Z,P)(meta)
    name=fn(g,'gguf_get_tensor_name',S,P,Z)
    offset=fn(g,'gguf_get_tensor_offset',Z,P,Z)
    size=fn(g,'gguf_get_tensor_size',Z,P,Z)
    with source.open('rb') as inp,dest.open('wb') as out:
        def block(raw):
            encoded=zstd.compress(raw,level)
            assert zstd.decompress(encoded)==raw
            out.write(struct.pack('<I',len(encoded)))
            out.write(encoded)
        head=inp.read(data)
        block(head)
        print('header',data,count,flush=True)
        for i in range(count):
            inp.seek(data+offset(meta,i))
            raw=inp.read(size(meta,i))
            assert len(raw)==size(meta,i)
            key=name(meta,i)
            ttype=struct.unpack_from('<I',head,head.rindex(key)+len(key)+36)[0]
            step={12:144,14:210}.get(ttype,1) if len(raw)<=30000000 else 1
            out.write(struct.pack('<B',len(key))+key+bytes([step]))
            block(layout(raw,step))
            if i%60==0: print(i,key,len(raw),out.tell(),flush=True)
    print('packed',dest.stat().st_size)
    fn(g,'gguf_free',None,P)(meta)


# Windows x64 ABI, pinned to the bundled llama.dll. Retain native defaults for
# the rest of both parameter records; structs >8 bytes passed by reference.
class Params(c.Structure):
    _fields_=[('v',I*80)]
class Batch(c.Structure):
    _fields_=[('n',I),('tokens',P),('embd',P),('pos',P),('n_seq',P),('seq',P),('logits',P)]

Load=c.CFUNCTYPE(None,P,P)
def read_block(f):
    length=int.from_bytes(f.read(4),'little')
    if not 0<length<300000000: raise ValueError('Invalid block')
    return zstd.decompress(f.read(length))

class Model:
    def __init__(self,gpu=True):
        if gpu:
            # This build reads explicit backend filenames in the ANSI code page.
            # Our launcher pins cwd to BASE, so use an ASCII relative filename.
            driver=BIN/'gpu'/'ggml-vulkan.dll'
            if Path.cwd().samefile(BASE):driver=driver.relative_to(BASE)
            fn(backend,'ggml_backend_load',P,S)(os.fsencode(driver))
        fn(backend,'ggml_backend_load_all_from_path',None,S)(os.fsencode(BIN))
        fn(ll,'llama_backend_init',None)()
        params=fn(ll,'llama_model_default_params',Params)()
        params.v[4]=99 if gpu else 0
        with (BIN/'hy.fx').open('rb') as f:
            head=read_block(f)
            # The model ties embeddings to output. The user-loader creates an
            # F32 output if no descriptor exists. Give it the shared Q6_K type.
            emb=head.rindex(b'token_embd.weight')+17
            final=head.rindex(b'blk.31.ffn_up.weight')+20
            assert struct.unpack_from('<I',head,emb)[0]==4
            head=head[:8]+struct.pack('<Q',355)+head[16:final+48]+struct.pack('<Q',13)+b'output.weight'+head[emb:emb+40]+struct.pack('<Q',1133087104-5096800)
            head+=bytes(-len(head)%32)
            meta=fn(g,'gguf_init_from_buffer',P,S,Z,Read)(head,len(head),Read(True,None))
            if not meta:raise ValueError('GGUF header')
            index={}
            while n:=f.read(1):
                k=f.read(n[0])
                step=f.read(1)[0]
                index[k]=f.tell(),step
                f.seek(int.from_bytes(f.read(4),'little'),1)
            name=fn(g,'ggml_get_name',S,P)
            size=fn(g,'ggml_nbytes',Z,P)
            write=fn(g,'ggml_backend_tensor_set',None,P,P,Z,Z)
            errors=[]
            seen=set()
            @Load
            def load(t,_):
                if errors:return
                try:
                    key=name(t)
                    if key==b'output.weight':key=b'token_embd.weight'
                    if key not in index:
                        if key.endswith(b'.bias'): data=bytes(size(t))
                        elif key.endswith((b'.k_scale',b'.v_scale')) and size(t)==4:data=struct.pack('<f',1.0)
                        else:raise ValueError(key)
                        write(t,data,0,size(t))
                        return
                    offset,step=index[key]
                    f.seek(offset)
                    data=restore(read_block(f),step)
                    if len(data)!=size(t):raise ValueError((key,len(data),size(t)))
                    write(t,data,0,len(data))
                    seen.add(key)
                except Exception as e:errors.append(e)
            self.model=fn(ll,'llama_model_init_from_user',P,P,Load,P,Params)(meta,load,None,params)
            fn(g,'gguf_free',None,P)(meta)
            if errors:raise errors[0]
            if not self.model or len(seen)!=len(index):raise ValueError(('missing',len(seen),len(index)))
        cp=fn(ll,'llama_context_default_params',Params)()
        cp.v[0]=cp.v[1]=cp.v[2]=256
        cp.v[7]=cp.v[8]=min(8,max(2,(os.cpu_count() or 8)//2))
        self.ctx=fn(ll,'llama_init_from_model',P,P,Params)(self.model,cp)
        if not self.ctx:raise RuntimeError('context failed')
        self.vocab=fn(ll,'llama_model_get_vocab',P,P)(self.model)
        self.mem=fn(ll,'llama_get_memory',P,P)(self.ctx)
        self.sampler=fn(ll,'llama_sampler_init_greedy',P)()
        self.tokenize=fn(ll,'llama_tokenize',I,P,S,I,P,I,c.c_bool,c.c_bool)
        self.batch=fn(ll,'llama_batch_get_one',Batch,P,I)
        self.decode=fn(ll,'llama_decode',I,P,Batch)
        self.sample=fn(ll,'llama_sampler_sample',I,P,P,I)
        self.end=fn(ll,'llama_vocab_is_eog',c.c_bool,P,I)
        self.piece=fn(ll,'llama_token_to_piece',I,P,I,S,I,I,c.c_bool)
        self.reset=fn(ll,'llama_memory_clear',None,P,c.c_bool)

    def translate(self,text,target,cancel=lambda:False):
        prompt=('<｜hy_begin▁of▁sentence｜><｜hy_User｜>将以下文本翻译为'+target+
                '，注意只需要输出翻译后的结果，不要额外解释：\n\n'+text+'<｜hy_Assistant｜>').encode()
        tokens=(I*192)()
        n=self.tokenize(self.vocab,prompt,len(prompt),tokens,len(tokens),False,True)
        if n<=0:return ''
        self.reset(self.mem,False)
        out=bytearray()
        buf=c.create_string_buffer(512)
        for step in range(42):
            if cancel():return ''
            if self.decode(self.ctx,self.batch(tokens,n)):raise RuntimeError('decode failed')
            t=self.sample(self.sampler,self.ctx,-1)
            if self.end(self.vocab,t):break
            size=self.piece(self.vocab,t,buf,len(buf),0,False)
            if size<=0:break
            out.extend(buf.raw[:size])
            if b'\n' in out and out.strip():break
            tokens[0]=t
            n=1
        return out.decode('utf8','ignore').strip().split('\n')[0].strip('“”" ')

    def close(self):
        fn(ll,'llama_sampler_free',None,P)(self.sampler)
        fn(ll,'llama_free',None,P)(self.ctx)
        fn(ll,'llama_model_free',None,P)(self.model)
        fn(ll,'llama_backend_free',None)()

