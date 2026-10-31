#!/usr/bin/env python3
# T8 decoder direction: find how update.bin (SoC ARM32 firmware) references
# the mcuapp.bin / net_update.c strings, to locate the MCU update module and
# determine whether it does any byte-level transform on mcuapp.bin.
import struct, sys, collections
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_OP_REG

PATH='extracted/instrument/v1_09/update.bin'
d=open(PATH,'rb').read()
N=len(d)
A0,A1=0x40000,0x2c0000

# string of interest offsets
STRINGS={
 0x293c7c:'Found different mcuapp.bin frontfilecrc',
 0x293cb4:'net_update.c path',
 0x29d523:"Start installing the MCU's mcuapp.bin",
 0x2a17d1:'This mcuapp.bin file machine type is legal',
 0x2a6fe8:'frontfilesize',
 0x2aafb5:'frontfilecrc',
 0x2c1995:'/usb/mcuapp.bin',
 0x2c1a94:'/sd/mcuapp.bin',
 0x2c579c:'mcuapp.bin',
}

md=Cs(CS_ARCH_ARM,CS_MODE_ARM)
md.detail=True
md.skipdata=False

adr_targets=collections.Counter()
lit_targets=collections.Counter()
lit_vals=collections.Counter()
movw={}
movt_hits=collections.Counter()
refs=collections.defaultdict(list)

def classify(t, addr):
    # nearest string
    best=None;bd=10**9
    for s in STRINGS:
        dd=abs(t-s)
        if dd<bd: bd=dd;best=s
    if bd<=16:
        refs[STRINGS[best]].append((addr,t,'near str +%d'% (t-best)))
        return True
    return False

insn_count=0
for ins in md.disasm(d[A0:A1],A0):
    insn_count+=1
    if ins.id==0: continue
    mn=ins.mnemonic
    # MOVW/MOVT construction
    if mn in ('movw','movt'):
        rd=ins.operands[0].reg if ins.operands and ins.operands[0].type==ARM_OP_REG else None
        if len(ins.operands)>1 and ins.operands[1].type==ARM_OP_IMM:
            imm=ins.operands[1].imm & 0xffff
            if mn=='movw':
                movw[rd]=(imm,ins.address)
            else:
                if rd in movw:
                    lo,la=movw[rd]
                    val=(imm<<16)|lo
                    if val in lit_vals: pass
                    lit_vals[val]+=1
                    if classify(val,ins.address): pass
    for op in ins.operands:
        if op.type==ARM_OP_IMM and op.imm>=0x200000 and op.imm<N:
            v=op.imm
            classify(v,ins.address); lit_targets[v]+=1
        elif op.type==ARM_OP_MEM and op.mem.base==15:  # pc-relative ldr
            tgt=ins.address+8+op.mem.disp
            if 0<=tgt<=N-4:
                val=struct.unpack_from('<I',d,tgt)[0]
                lit_vals[val]+=1
                if 0x200000<=val<N:
                    lit_targets[val]+=1; classify(val,ins.address)
        elif op.type==ARM_OP_REG and op.reg==15:
            pass

print('ARM insns',insn_count)
print('immediate/literal targets in strings:')
for k,v in refs.items(): print(' ',k,v[:8],'...' if len(v)>8 else '', 'n=',len(v))
print('top literal values in file range 0x200000-0x2c7000:')
c=collections.Counter({k:v for k,v in lit_vals.items() if 0x200000<=k<0x2c7000})
for v,n in c.most_common(30):
    # is it a string offset?
    print('  %08x %d'%(v,n))
