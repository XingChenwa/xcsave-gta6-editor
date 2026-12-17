"""ASAV story validation from xcsaveps5/builtin_editor/jsav.py, excluding file access and mutation."""
import json
import math
import struct

def finite_float(value):
    result=float(value)
    if not math.isfinite(result): raise ValueError('Non-finite JSON number')
    return result

class DuplicateKeyError(ValueError):
    """A JSON object contains the same key more than once."""

def decode(raw):
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise DuplicateKeyError('Duplicate JSON key: '+k)
            d[k]=v
        return d
    return json.loads(raw, object_pairs_hook=unique, parse_float=finite_float, parse_constant=lambda s: (_ for _ in ()).throw(ValueError(s)))

def _envelope_spans(raw,end):
    """Byte spans of every block in the JSAV envelope plus (code count, script count). Raises ValueError unless the
    text after the index is exactly {"CodeSaveBlocks":[...],"ScriptSaveBlocks":[...]} (whitespace and NUL padding
    allowed). Latin-1 keeps character offsets equal to byte offsets; JSON structure is ASCII, so UTF-8 text inside
    strings cannot move a boundary."""
    text=raw.decode('latin-1');dec=json.JSONDecoder();n=len(text);i=end
    def skip(j):
        while j<n and text[j] in ' \t\r\n\0':j+=1
        return j
    def expect(j,ch):
        j=skip(j)
        if j>=n or text[j]!=ch:raise ValueError('Unexpected JSAV envelope')
        return j+1
    spans=[];counts=[]
    i=expect(i,'{')
    for index,key in enumerate(('CodeSaveBlocks','ScriptSaveBlocks')):
        if index:i=expect(i,',')
        i=skip(i)
        try:name,i=dec.raw_decode(text,i)
        except ValueError:raise ValueError('Unexpected JSAV envelope') from None
        if name!=key:raise ValueError('Unexpected JSAV envelope')
        i=expect(i,':');i=expect(i,'[');i=skip(i);count=0
        if i<n and text[i]==']':i+=1
        else:
            while True:
                i=skip(i)
                try:value,stop=dec.raw_decode(text,i)
                except ValueError:raise ValueError('Unexpected JSAV envelope') from None
                if not isinstance(value,dict):raise ValueError('Unexpected JSAV envelope')
                spans.append((i,stop));count+=1;i=skip(stop)
                if i<n and text[i]==',':
                    i+=1;continue
                i=expect(i,']');break
        counts.append(count)
    i=expect(i,'}')
    if skip(i)!=n:raise ValueError('Unexpected JSAV envelope')
    return spans,tuple(counts)


class Save:
    source_format='jsav'   # 'asav' when decoded from a verified console ASAV file
    container=None         # original ASAV or SLAYER1 bytes for wrapped snapshots

    def __init__(self, raw):
        if len(raw)<16: raise ValueError("Truncated JSAV header")
        self.raw=bytes(raw); self.edits={}; self._original_readonly=set(); self._block_key_status={}
        magic,version,self.code,self.script=struct.unpack_from('<4sIII',raw)
        if magic!=b'JSAV' or version!=3: raise ValueError('Expected decrypted JSAV v3')
        count=self.code+self.script; end=16+20*count
        if not 0<count<=10000 or end>len(raw): raise ValueError('Invalid index')
        self.entries={}; previous=end; indexed=[]
        for i in range(count):
            h,a,b,o,n=struct.unpack_from('<IIIII',raw,16+i*20)
            if h in self.entries or o<previous or n==0 or o+n>len(raw): raise ValueError('Invalid block range')
            try: obj=decode(raw[o:o+n])
            except DuplicateKeyError:
                self._original_readonly.add(h); obj=json.loads(raw[o:o+n])
            root='$0x7a47cb05' if i<self.code else '$0x24d043f2'
            if not isinstance(obj,dict) or not isinstance(obj.get(root),dict) or f'$0x{h:08x}' not in obj[root]: raise ValueError('Block hash mismatch')
            self.entries[h]=(i,o,n); previous=o+n
            indexed.append((o,o+n))
        # Verify the JSON envelope: it must be exactly {"CodeSaveBlocks":[...],"ScriptSaveBlocks":[...]} and every
        # index entry must cover exactly the bytes of the matching array element. v0.65: a byte-span check replaces
        # the old decode-twice-and-compare (identical bytes are a stronger guarantee; opening is much faster).
        spans,counts=_envelope_spans(raw,end)
        if counts!=(self.code,self.script):raise ValueError('Envelope block count mismatch')
        if spans!=indexed:raise ValueError('Envelope/index content mismatch')
