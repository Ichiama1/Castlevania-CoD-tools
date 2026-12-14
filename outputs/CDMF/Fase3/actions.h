// Included after the original CDMF and CDAPI adapters. US 1.15.0 only.
namespace Extra {
constexpr unsigned Native=337, First=Native+AureaActions::kStrikes-1, Limit=128;
static_assert(Native==kActionCount && First==0x158);
constexpr uint32_t Pad=0xB40CD0, Hero=0xB41200, Root=0xffff;
#ifdef CDMF_TIMELINE
void ConfigureEvents(uint8_t*,unsigned,uint32_t);
void AdvanceEvents(X86Context&,uint8_t*);
constexpr unsigned Block=48*64;
#else
constexpr unsigned Block=144;
#endif
constexpr unsigned Row=64, MaxBytes=8*1024*1024;
struct Entry {
    uint32_t motion, duration, parent, key, begin, end, reserved, reserved2;
    char name[32];
};
static_assert(sizeof(Entry)==Row);
Entry entries[Limit]{};
unsigned count=0, slot=0, state=0;
uint32_t table=0, source=0, blocks=0;
CatalogEntry* owner=nullptr;
constexpr char pack[]="movcdmf.dar";
uint32_t Hash(const uint8_t* p,unsigned n) {
    uint32_t h=2166136261u;
    for(unsigned i=0;i<n;++i) h=(h^p[i])*16777619u;
    return h;
}
bool Registered(uint8_t* base,unsigned key) {
    auto node=X86_MEM32(0x99A454+(key&127)*4);
    for(int i=0;i<256 && node;++i) {
        if(X86_MEM32(node+4)==key) return X86_MEM32(node+8)!=0;
        node=X86_MEM32(node);
    }
    return node!=0;
}
bool Parse(uint8_t* base) {
    static uint8_t data[MaxBytes];
    static uint8_t index[16384];
    uint32_t size=0;
    const auto* path=L"assets/data/act-index.dar";
    if(!ReadPrefix(path,index,160,size)||size>sizeof(index)||!IsDar(index,size)||
       U32(index+16)!=1||U32(index+32)!=1||U32(index+36)!=0x43444143||U32(index+40)!=96||
       U32(index+128)!=0x334B4943||U32(index+132)!=1)return false;
    const unsigned n=U32(index+136);
    if(!n||n>Limit||U32(index+140)!=Row||U32(index+44)!=32+n*Row||
       size<160+n*Row||!ReadPrefix(path,index,size,size)||
       Hash(index+160,n*Row)!=U32(index+152)||U32(index+156)!=First)return false;
    const unsigned bytes=U32(index+144);
    if(bytes<32+n*16||bytes>MaxBytes||
       !ReadPrefix(L"assets/data/movcdmf.dar",data,bytes,size)||size!=bytes||
       !IsDar(data,bytes)||U32(data+16)!=n||Hash(data,size)!=U32(index+148))return false;
    unsigned previous=32+n*16;
    for(unsigned i=0;i<n;++i) {
        auto& e=entries[i];
        auto* dest=reinterpret_cast<uint8_t*>(&e);
        for(unsigned k=0;k<Row;++k)dest[k]=index[160+i*Row+k];
        if(e.motion!=0x3e00+i||e.duration<5||e.duration>600||!ValidText(e.name)||
           e.key<1||e.key>2||e.reserved||e.reserved2||Registered(base,e.motion))return false;
        if(e.parent==Root) { if(e.begin||e.end)return false; }
        else if(e.parent>=i||e.begin<1||e.end<e.begin||e.end>=entries[e.parent].duration)return false;
        for(unsigned j=0;j<i;++j) {
            const auto& a=entries[j];
            if(e.parent==a.parent && e.key==a.key && e.begin<=a.end && a.begin<=e.end)return false;
            unsigned c=0;
            while(c<32&&e.name[c]&&e.name[c]==a.name[c])++c;
            if(c==32||e.name[c]==a.name[c])return false;
        }
        const auto at=32+16*i;
        const unsigned start=at+U32(data+at+8),len=U32(data+at+12);
        if(U32(data+at)!=e.motion||U32(data+at+4)!=18||start%128||start<previous||
           start>size||len<128||len>size-start)return false;
        const auto* p=data+start;
        if(U32(p)!=0xff010001||U32(p+4)!=e.duration||U32(p+16)>len-16||U32(p+20)>len-8)return false;
        const auto* rig=p+U32(p+16);
        if(U32(rig)!=0xff010003||(U32(rig+4)&65535)!=33||U32(p+U32(p+20))!=0xff010002)return false;
        previous=start+len;
    }
    count=n;
    return true;
}
void Status(uint32_t stage) {
    state=stage;
    uint32_t report[]={0x334b4943,stage,Native,First,count,slot,table,source,blocks};
    WriteCdApiCapture(L"cdmf-actions.tmp",L"cdmf-actions.bin",report,sizeof(report));
}
void Event(uint8_t* base,uint32_t p,uint16_t target,uint16_t start) {
    X86_MEM16(p)=start;
    X86_MEM16(p+2)=0xfffe;
    X86_MEM16(p+16)=target;
    X86_MEMF32(p+36)=.12f;
}
bool Build(X86Context& ctx,uint8_t* base,uint32_t original) {
    unsigned pointers=((First+count)*4+15)&~15u;
    if(!table) {
        table=CallGame(ctx,base,__imp__sub_00014CD0,pointers+Block*count);
        if(!table)return false;
        blocks=table+pointers;
        for(unsigned j=0;j<count*Block;j+=4)X86_MEM32(blocks+j)=0;
        for(unsigned i=0;i<count;++i) {
            const auto a=blocks+i*Block;
            X86_MEM32(table+(First+i)*4)=a;
            X86_MEM32(a)=1;
            X86_MEM32(a+4)=entries[i].motion;
            X86_MEM32(a+8)=0xffffffffu;
            Event(base,a+48,0x7f,uint16_t(entries[i].duration-1));
#ifdef CDMF_TIMELINE
            ConfigureEvents(base,i,a);
#endif
            Event(base,a+Block-48,uint16_t(First+i),0xffff);
        }
    }
    unsigned n=Native;
    if(activeWeapon&&original==cdmfActions)n+=activeWeapon->weapon.motionCount-1;
    if(n>First)return false;
    for(unsigned j=0;j<First;++j)X86_MEM32(table+j*4)=X86_MEM32(original+4*(j<n?j:0));
    source=original;
    owner=activeWeapon;
    Status(4);
    return true;
}
}
void LoadActions(X86Context& ctx,uint8_t* base) {
    using namespace Extra;
    if(state>=3||ctx.esp<0x10000||X86_MEM32(0xB25518)||X86_MEM8(0x99E4DC))return;
    const auto actor=X86_MEM32(0xB41394);
    if(actor<0x10000||(X86_MEM8(actor+0xEE)&0x18)!=0x18||!X86_MEM32(0xB241D8))return;
    const auto eq=X86_MEM32(0xB413A4);
    if(!eq||eq>0x52f||!X86_MEM32(0x99A760+eq*8))return;
    if(state==0) {
        state=9;
        if(!Parse(base)){Status(9);return;}
        for(unsigned i=0x52f;i>=0x51e;--i) {
            bool used=false;
            for(unsigned j=0;j<weaponCount;++j)
                if(catalog[j].weapon.modelSlot==i||catalog[j].weapon.iconSlot==i)used=true;
            if(!used&&!X86_MEM32(0x4C95F0+4*i)&&!X86_MEM32(0x99A760+8*i)){slot=i;break;}
        }
        if(!slot){Status(10);return;}
        char name[32]="movcdmf.dar";
        uint8_t header[32];uint32_t bytes=0;
        const auto path=MakePath(ctx,base,name);
        if(!path||!ReadPrefix(L"assets/data/movcdmf.dar",header,32,bytes)){Status(11);return;}
        X86_MEM32(0x4C95F0+4*slot)=bytes;
        X86_MEM32(0x4CB4A8+4*slot)=path;
        state=2;
        CallGame(ctx,base,__imp__sub_00036970,slot);
    }
    if(state==2&&X86_MEM32(0x99A760+slot*8)) {
        for(unsigned i=0;i<count;++i)if(!Registered(base,entries[i].motion))return;
        Status(3);
    }
}
bool IsExpandedWeaponTable(uint32_t current) {
    return current==cdmfActions || (current==Extra::table&&Extra::source==cdmfActions);
}
void UpdateCdmfAction(X86Context& ctx,uint8_t* base) {
    using namespace Extra;
    if(ctx.esi!=Hero)return;
    auto& current=X86_MEM32(Hero+0x20);
    const bool wasExpanded=table&&current==table;
    if(wasExpanded)current=source;
    UpdateLegacyAction(ctx,base);
    if((state!=3&&state!=4)||!current)return;
    if(!wasExpanded||source!=current||owner!=activeWeapon) {
        auto idle=X86_MEM32(current);
        if(idle<0x10000||X86_MEM32(idle+4)!=0xa43)return;
        if(!Build(ctx,base,current)){Status(12);return;}
    }
    current=table;
#ifdef CDMF_TIMELINE
    AdvanceEvents(ctx,base);
#endif
}
void PickNewAction(X86Context& ctx,uint8_t* base) {
    using namespace Extra;
    if(ctx.esi!=Hero||state!=4||X86_MEM32(Hero+0x20)!=table)return;
    const auto action=X86_MEM32(Hero+0x24);
    const bool guard=action==0x1d && (X86_MEM16(Pad+2)&0x100);
    const bool custom=action>=First&&action<First+count;
    if(!guard&&!custom)return;
    const auto x=X86_MEM16(Pad)&0x400, y=X86_MEM16(Pad+2)&0x10;
    if((!x&&!y)||(x&&y))return;
    const auto key=x?1u:2u;
    const auto parent=guard?Root:action-First;
    const float tick=X86_MEMF32(Hero+0x28)*60.f;
    for(unsigned i=0;i<count;++i){
        const auto& e=entries[i];
        if(e.key!=key||e.parent!=parent)continue;
        if(custom&&(tick+.05f<e.begin||tick>e.end+.95f))continue;
        ctx.eax=blocks+i*Block+Block-48;
        return;
    }
}
