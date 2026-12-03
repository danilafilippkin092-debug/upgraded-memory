#!/usr/bin/env python3
"""Offline IORT research for DBY-W09 VD, from owner runtime DTB.
No publication into UEFI, no device access, no fabricated DMA endpoints.
Reference: ARM DEN 0049D, IORT rev 0, SMMUv1/v2 node rev 1.
"""
import argparse
import hashlib
import json
import struct
import subprocess
from pathlib import Path

# Only hardware topology extracted from the active owner FDT is retained.
SMMUS = (
    dict(name="apps-smmu", base=0x15000000, span=0x100000,
         global_gsiv=[96,97],
         context_gsiv=list(range(129,151))+list(range(213,225))+
         list(range(347,378))+list(range(427,442))+
         [444,450,451,453,455,456,457]+list(range(722,730))+[739]),
    dict(name="kgsl-smmu", base=0x03da0000, span=0x10000,
         global_gsiv=[704,705], context_gsiv=list(range(710,718))),
)
# DT SPI +32 => GSIV; all extracted IRQs use IRQ_TYPE_LEVEL_HIGH.
# Generic SMMUv2 model is a research choice, not proof of compatibility.
def node(s):
    global_irqs=s["global_gsiv"]
    ctx=s["context_gsiv"]
    assert len(global_irqs)==2
    # No flags asserting DVM/coherency without evidence. No PMU/ITS claims.
    irqs=b"".join(struct.pack("<II",i,0) for i in global_irqs+ctx)
    payload=struct.pack("<QQ7I",s["base"],s["span"],1,0,60,len(ctx),76,0,0)+irqs
    return struct.pack("<BHBIII",3,16+len(payload),1,0,0,0)+payload

def table():
    payload=struct.pack("<III",len(SMMUS),48,0)+b"".join(map(node,SMMUS))
    out=bytearray(struct.pack("<4sIBB6s8sI4sI",b"IORT",36+len(payload),0,0,
                              b"HUAWEI",b"DBYW09VD",1,b"DBY9",1)+payload)
    out[9]=(-sum(out))&255
    return bytes(out)

def verify(t):
    assert t[:4]==b"IORT" and len(t)==struct.unpack_from("<I",t,4)[0]
    assert sum(t)%256==0
    count,pos,res=struct.unpack_from("<III",t,36)
    assert (count,pos,res)==(2,48,0)
    for s,expected in zip(SMMUS,(96,8)):
        typ,n,rev,ident,maps,mapoff=struct.unpack_from("<BHBIII",t,pos)
        assert (typ,rev,ident,maps,mapoff)==(3,1,0,0,0)
        base,span,model,flags,go,cn,co,pn,po=struct.unpack_from("<QQ7I",t,pos+16)
        assert (base,span,model,flags,go,cn,co,pn,po)==(s["base"],s["span"],1,0,60,expected,76,0,0)
        assert n==76+8*cn
        assert [struct.unpack_from("<II",t,pos+go+8*i) for i in range(2)]==[(v,0) for v in s["global_gsiv"]]
        assert [struct.unpack_from("<II",t,pos+co+8*i) for i in range(cn)]==[(v,0) for v in s["context_gsiv"]]
        pos+=n
    assert pos==len(t)

def verify_kona_dtb(path):
    """Compare the IORT's two SMMUs to the board's flattened vendor device tree."""
    def read(node, prop, kind="x"):
        return subprocess.check_output(["fdtget", "-t", kind, str(path), node, prop],
                                       text=True).split()

    def cells(node, prop):
        return [int(v, 16) for v in read(node, prop)]

    def require(match, context):
        if not match:
            raise ValueError(f"DTB disagrees with IORT: {context}")

    def inherited_irq_parent(node):
        while True:
            props = subprocess.check_output(["fdtget", "-p", str(path), node], text=True).split()
            if "interrupt-parent" in props:
                return cells(node, "interrupt-parent")
            if node == "/":
                raise ValueError("No interrupt-parent for SMMU")
            node = node.rsplit("/", 1)[0] or "/"

    require(cells("/", "qcom,msm-id")[0] == 0x164, "Kona SoC ID")
    require(cells("/soc", "#address-cells") == [1] and
            cells("/soc", "#size-cells") == [1], "Kona vendor bus cells")
    gic = "/soc/interrupt-controller@17a00000"
    require("arm,gic-v3" in read(gic, "compatible", "s") and
            cells(gic, "#interrupt-cells") == [3], gic)
    for s in SMMUS:
        node_path = f"/soc/{s['name']}@{s['base']:x}"
        require("qcom,qsmmu-v500" in read(node_path, "compatible", "s"), node_path)
        require(cells(node_path, "reg")[:2] == [s["base"], s["span"]], node_path + "/reg")
        require(cells(node_path, "#global-interrupts") == [2], node_path + "/#global-interrupts")
        require(inherited_irq_parent(node_path) == cells(gic, "phandle"), node_path + "/interrupt-parent")
        expected = [v for gsiv in s["global_gsiv"] + s["context_gsiv"] for v in (0, gsiv - 32, 4)]
        require(cells(node_path, "interrupts") == expected, node_path + "/interrupts")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--verify-dtb", type=Path, help="Check SMMU MMIO, interrupt parent and all GSIVs against a Kona vendor FDT")
    args=p.parse_args()
    evidence = verify_kona_dtb(args.verify_dtb) if args.verify_dtb else None
    args.out.mkdir(parents=True,exist_ok=True)
    t=table()
    verify(t)
    (args.out/"IORT-research.aml").write_bytes(t)
    report={
        "status":"OFFLINE ONLY: two SMMUv2 candidate nodes, no endpoint nodes; not for firmware",
        "runtime_dtb_sha256":"03a21a62aa0bea35e0dd2df2af3b80aa8901fafdc9bc75bd770d45c5f2af5dfb",
        "smmus":SMMUS,
        "usb_iommu_specifiers":[{"base":"0x0a600000","target":"apps-smmu","sid":"0x0","mask":"0x0"},
                                 {"base":"0x0a800000","target":"apps-smmu","sid":"0x20","mask":"0x0"}],
        "pcie_dt_iommu_map":[{"segment":i,"target":"apps-smmu","entries":[{"rid":0,"sid":s,"length":1},{"rid":256,"sid":s+1,"length":1}]} for i,s in enumerate((0x1c00,0x1c80,0x1d00))],
        "ufs":"No explicit iommus property; no mapping inferred",
        "blockers":["Verify context bank IRQ indexing and secure/nonsecure global interrupt order",
                    "Verify QSMMU-specific programming, page walk coherency, DVM and PMU",
                    "Match named components to real ACPI namespace and Windows drivers",
                    "Confirm DMA width, PCIe/MCFG and Qualcomm MSI controller handling",
                    "Verify UFS DMA/IOMMU routing; no inferred SID",
                    "No ACPI installation or hardware validation"],
        "iort_bytes":len(t),"iort_sha256":hashlib.sha256(t).hexdigest()}
    if evidence:
        report["verified_smmu_dtb_sha256"] = evidence
    (args.out/"IORT-topology.json").write_text(json.dumps(report,indent=2)+"\n")
    print("IORT structural validation passed:",len(t),"bytes; two SMMUv2 nodes")
if __name__=="__main__":
    main()
