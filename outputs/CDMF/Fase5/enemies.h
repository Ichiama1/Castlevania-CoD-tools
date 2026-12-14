// CDMF PC 1.15.0 US. Evaluate an extra native clip only for its matching DAR instance.
namespace EnemyMoves {
constexpr unsigned Max=128, First=0x3f00, Magic=0x354d4443;
struct Binding {
    uint32_t original, added, frames, begin, end, offset, oldBytes, newBytes, oldHash, newHash, bones, slot;
    char name[32], archive[32];
};
static_assert(sizeof(Binding)==112);
struct Match { uint32_t from,to; bool captured; };
Binding rows[Max]{};
Match cache[Max]{};
unsigned count=0, resource=0, bytes=0, checksum=0;
unsigned offsets[Max]{};
bool tried=false, capture=false;
void Report(unsigned stage,unsigned a=0,unsigned b=0,unsigned c=0,unsigned d=0) {
    static unsigned last=0;
    if(!capture||last>=stage)return;
    last=stage;
    unsigned data[]={stage,a,b,c,d};
    WriteCdApiCapture(L"enemy-status.tmp",L"enemy-status.bin",data,sizeof(data));
}
void Load() {
    tried=true;
    wchar_t value[2]{};
    capture=GetEnvironmentVariableW(L"CDMF_ENEMY_CAPTURE",value,2)==1&&value[0]=='1';
    Report(1);
    static uint8_t raw[16384];
    uint32_t size=0;
    const auto* path=L"assets/data/en-index.dar";
    if(!ReadPrefix(path,raw,160,size)||size>sizeof(raw)||!IsDar(raw,size)||
       U32(raw+16)!=1||U32(raw+32)!=1||U32(raw+36)!=Magic||U32(raw+40)!=96||
       U32(raw+128)!=Magic||U32(raw+132)!=2||U32(raw+140)!=sizeof(Binding))return;
    const unsigned n=U32(raw+136);
    Report(2,n,size);
    if(!n||n>Max||U32(raw+44)!=32+n*sizeof(Binding)||size<160+n*sizeof(Binding)||
       !ReadPrefix(path,raw,size,size)||Extra::Hash(raw+160,n*sizeof(Binding))!=U32(raw+144))return;
    Report(3,n);
    for(unsigned j=0;j<n;++j) {
        auto& e=rows[j];
        for(unsigned i=0;i<sizeof(e);++i)reinterpret_cast<uint8_t*>(&e)[i]=raw[160+j*sizeof(e)+i];
        if(e.added!=First+j||!e.original||e.original>=0x10000||
           (e.original>=First&&e.original<First+Max)||!e.slot||e.slot>=0x7ae||!e.bones||e.bones>255||
           !e.frames||e.frames>65535||e.begin>e.end||e.end>e.frames||
           e.oldBytes<128||e.newBytes<128||e.offset<128||e.offset%128||
           e.offset>0x4000000||e.newBytes>0x800000||e.oldBytes>0x800000)return;
        for(unsigned k=0;k<j;++k) {
            const auto& b=rows[k];
            if(b.original==e.original&&b.slot==e.slot&&b.end>=e.begin&&b.begin<=e.end)return;
        }
    }
    bytes=U32(raw+148);checksum=U32(raw+152);
    count=n;
    Report(4,n);
}
bool Find(uint8_t* base,unsigned id,uint32_t addr,uint32_t size) {
    auto node=X86_MEM32(0x99A454+(id&127)*4);
    for(unsigned n=0;node&&n<256;++n) {
        if(X86_MEM32(node+4)==id&&X86_MEM32(node+8)==addr&&X86_MEM32(node+12)==size)return true;
        node=X86_MEM32(node);
    }
    return false;
}
bool Valid(uint8_t* base,uint32_t addr,uint32_t size,uint32_t hash,const Binding& e) {
    if(X86_MEM32(addr)!=0xff010001||(X86_MEM32(addr+4)&65535)!=e.frames)return false;
    const auto rig=X86_MEM32(addr+16);
    if(rig>size-16||X86_MEM32(addr+rig)!=0xff010003||X86_MEM16(addr+rig+4)!=e.bones)return false;
    uint32_t h=2166136261u;
    for(unsigned k=0;k<size;++k)h=(h^X86_MEM8(addr+k))*16777619u;
    if(h!=hash)Report(9,addr,size,h,hash);
    return h==hash;
}
}
void LoadOpponents(X86Context& ctx,uint8_t* base) {
    using namespace EnemyMoves;
    if(tried||ctx.esp<0x10000||X86_MEM32(0xB25518)||X86_MEM8(0x99E4DC))return;
    const auto actor=X86_MEM32(0xB41394);
    if(actor<0x10000||(X86_MEM8(actor+0xEE)&0x18)!=0x18||!X86_MEM32(0xB241D8))return;
    const auto eq=X86_MEM32(0xB413A4);
    if(!eq||eq>0x52f||!X86_MEM32(0x99A760+eq*8))return;
    Load();
    if(!count)return;
    static uint8_t raw[8*1024*1024];
    uint32_t size=0;
    if(bytes<32+count*16||bytes>sizeof(raw)||
       !ReadPrefix(L"assets/data/en-moves.dar",raw,bytes,size)||size!=bytes||
       !IsDar(raw,size)||U32(raw+16)!=count||Extra::Hash(raw,size)!=checksum)return;
    unsigned previous=32+count*16;
    for(unsigned j=0;j<count;++j) {
        auto& e=rows[j];
        unsigned pos=32+16*j, at=pos+U32(raw+pos+8);
        if(U32(raw+pos)!=e.added||U32(raw+pos+4)!=18||U32(raw+pos+12)!=e.newBytes||
           at<previous||at%128||at>size||e.newBytes>size-at||
           Extra::Registered(base,e.added)||Extra::Hash(raw+at,e.newBytes)!=e.newHash)return;
        if(U32(raw+at)!=0xff010001||(U32(raw+at+4)&65535)!=e.frames)return;
        unsigned r=U32(raw+at+16),t=U32(raw+at+20);
        if(r>e.newBytes-16||t>e.newBytes-8||U32(raw+at+r)!=0xff010003||
           (U32(raw+at+r+4)&65535)!=e.bones||U32(raw+at+t)!=0xff010002)return;
        offsets[j]=at;
        previous=at+e.newBytes;
    }
    Report(5,count,bytes);
    // US 1.15.0: unused kepb020, immediately before the CDMF item range.
    // Never consume Hector's last free slot or displace a supplied kepb020.
    constexpr unsigned i=0x51d;
    if(X86_MEM32(0x4C95F0+4*i)||X86_MEM32(0x99A760+8*i)||
       ReadPrefix(L"assets/data/kepb020.dar",raw,1,size))return;
    char name[32]="en-moves.dar";
    auto path=MakePath(ctx,base,name);
    if(!path)return;
    X86_MEM32(0x4C95F0+4*i)=bytes;
    X86_MEM32(0x4CB4A8+4*i)=path;
    resource=i;
    CallGame(ctx,base,__imp__sub_00036970,i);
}
uint32_t EnemyVariant(uint8_t* base,uint32_t clip,uint32_t tick) {
    using namespace EnemyMoves;
    if(!resource)return clip;
    const auto bank=X86_MEM32(0x99A760+8*resource);
    if(!bank)return clip;
    const auto duration=X86_MEM32(clip+4)&65535;
    const auto frame=(tick>>8)>duration?duration:tick>>8;
    for(unsigned i=0;i<count;++i) {
        const auto& e=rows[i];
        if(e.frames!=duration||frame<e.begin||frame>e.end)continue;
        const auto owner=X86_MEM32(0x99A760+8*e.slot);
        if(!owner||owner+e.offset!=clip)continue;
        const auto capacity=X86_MEM32(0x4C95F0+4*e.slot);
        if(e.offset>capacity||e.oldBytes>capacity-e.offset)continue;
        const auto target=bank+offsets[i];
        if(!Find(base,e.original,clip,e.oldBytes))continue;
        Report(6,e.original,clip,target);
        if(!Find(base,e.added,target,e.newBytes))continue;
        Report(7,e.original,clip,target);
        auto& m=cache[i];
        if(m.from!=clip||m.to!=target) {
            if(!Valid(base,clip,e.oldBytes,e.oldHash,e)||!Valid(base,target,e.newBytes,e.newHash,e))continue;
            m={clip,target,false};
        }
        Report(10,e.original,clip,target);
        return target;
    }
    return clip;
}
// Diagnostic only, one sample per binding after native channel evaluation.
void EnemySample(uint8_t* base,uint32_t mixer,uint32_t clip,uint32_t tick) {
    using namespace EnemyMoves;
    if(!capture)return;
    for(unsigned i=0;i<count;++i) {
        auto& m=cache[i];
        const auto& e=rows[i];
        if(m.to!=clip||m.captured||tick/256<(e.begin+e.end)/2||tick/256>e.end)continue;
        auto ptr=X86_MEM32(mixer+16);
        if(!ptr||X86_MEM32(mixer+20)!=e.bones)return;
        static uint32_t data[8+255*32];
        data[0]=Magic;data[1]=e.original;data[2]=e.added;data[3]=tick;
        data[4]=mixer;data[5]=e.bones;data[6]=m.from;data[7]=clip;
        for(unsigned j=0;j<32*e.bones;++j)data[8+j]=X86_MEM32(ptr+j*4);
        wchar_t path[]=L"enemy-00.bin";
        const wchar_t* digits=L"0123456789abcdef";
        path[6]=digits[i>>4];path[7]=digits[i&15];
        WriteCdApiCapture(L"enemy-sample.tmp",path,data,32+e.bones*128);
        m.captured=true;
    }
}
