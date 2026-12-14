// CDMF 7, US 1.15.0. Loaded alongside the original CDAPI and the extended tables.
namespace Timeline {
constexpr unsigned Magic=0x37545645, Max=1024;
struct Cue { unsigned motion,kind,start,end,value,radius; int forward; unsigned tag; };
static_assert(sizeof(Cue)==32);
Cue cues[Max]{};
unsigned total=0,first[128]{},size[128]{},active=~0u,played=0,contacts=0,serial=0;
int last=-1;
bool loaded=false;
unsigned collider=0;
void Log(unsigned kind,unsigned id,unsigned frame,unsigned a=0,unsigned b=0,unsigned c=0,unsigned d=0) {
    static void* file=nullptr;
    if(!file)file=CreateFileW(L"cdmf-events.bin",0x40000000,3,nullptr,2,0x80,nullptr);
    if(file==invalidHandle)return;
    uint32_t written=0,line[]={Magic,++serial,kind,id,frame,a,b,c,d};
    WriteFile(file,line,sizeof(line),&written,nullptr);
}
bool Read() {
    static uint8_t raw[34816],idx[16384];
    unsigned n=0,m=0;
    if(!ReadPrefix(L"assets/data/evt-index.dar",raw,160,n)||n>sizeof(raw)||
       !ReadPrefix(L"assets/data/evt-index.dar",raw,n,n)||!IsDar(raw,n)||
       U32(raw+16)!=1||U32(raw+32)!=1||U32(raw+36)!=Magic||U32(raw+40)!=96||
       U32(raw+128)!=Magic||U32(raw+132)!=1||U32(raw+140)!=sizeof(Cue))return false;
    auto count=U32(raw+136);
    if(!count||count>Max||160+count*sizeof(Cue)>n||U32(raw+44)!=32+count*sizeof(Cue)||
       Extra::Hash(raw+160,count*sizeof(Cue))!=U32(raw+144))return false;
    if(!ReadPrefix(L"assets/data/act-index.dar",idx,160,m)||m>sizeof(idx)||
       !ReadPrefix(L"assets/data/act-index.dar",idx,m,m)||Extra::Hash(idx,m)!=U32(raw+148))return false;
    for(unsigned i=0;i<count;i++) {
        auto& e=cues[i];
        for(unsigned b=0;b<sizeof(Cue);++b)reinterpret_cast<uint8_t*>(&e)[b]=raw[160+sizeof(Cue)*i+b];
        unsigned j=e.motion-0x3e00;
        if(j>=Extra::count||e.kind<1||e.kind>4||e.start<1||e.end<e.start||
           e.end>=Extra::entries[j].duration-1||e.forward< -500||e.forward>500||
           e.tag||(e.kind>=3&&e.forward)||(i&&cues[i-1].motion>e.motion)||size[j]>=10)return false;
        if(size[j]){
            auto& prev=cues[i-1];
            if(prev.start>e.start||(prev.start==e.start&&prev.kind>=e.kind))return false;
        }
        if(e.kind==1){
            if(e.radius<10||e.radius>500||!e.value||e.value>500||e.start<2)return false;
            for(unsigned k=0;k<size[j];k++) {
                auto& prev=cues[first[j]+k];
                if(prev.kind==1&&prev.end+2>=e.start)return false;
            }
        } else if(e.start!=e.end||e.radius||(e.kind==2&&(!e.value||e.value>3))||
                  (e.kind==3&&e.value>65535)||(e.kind==4&&e.value>1))return false;
        if(!size[j])first[j]=i;
        ++size[j];
    }
    total=count;
    return true;
}
unsigned Current(uint8_t* base) {
    if(!total||!Extra::table||X86_MEM32(Extra::Hero+0x20)!=Extra::table)return ~0u;
    const unsigned j=X86_MEM32(Extra::Hero+0x24)-Extra::First;
    return j<Extra::count?j:~0u;
}
unsigned Frame(uint8_t* base) {
    float age=X86_MEMF32(Extra::Hero+0x28)*60.f;
    return age>=0&&age<602?unsigned(age+.05f):999u;
}
const Cue* Window(uint8_t* base) {
    auto j=Current(base);
    if(j>=128||active!=j)return nullptr;
    auto t=Frame(base);
    for(unsigned k=0;k<size[j];++k){
        auto& e=cues[first[j]+k];
        if(e.kind==1&&t>=e.start&&t<=e.end)return &e;
    }
    return nullptr;
}
}
void Extra::ConfigureEvents(uint8_t* base,unsigned j,uint32_t a) {
    if(!Timeline::loaded) {
        Timeline::loaded=true;
        bool ok=Timeline::Read();
        Timeline::Log(ok?1:9,0,0,Timeline::total);
    }
    if(!Timeline::total||!Timeline::size[j])return;
    unsigned n=0,gate=0;
    auto emit=[&](unsigned lo,unsigned hi,unsigned flag,bool sound=false){
        auto p=a+48*(++n);
        X86_MEM16(p)=uint16_t(lo); X86_MEM16(p+2)=uint16_t(hi);
        X86_MEM16(p+16)=0xffff; X86_MEM16(p+18)=sound?0x15:0x10;
        X86_MEM32(p+28)=flag; X86_MEM32(p+32)=sound?2:1;
        X86_MEM32(p+36)=0;
    };
    for(unsigned k=0;k<Timeline::size[j];++k) {
        auto& e=Timeline::cues[Timeline::first[j]+k];
        if(e.kind==4)emit(e.start,e.start,e.value?0xbc:0xbb,true);
        if(e.kind!=1)continue;
        if(!gate){
            emit(0xffff,0xffff,0x40080);
            emit(0xffff,0xffff,0x1b);
            X86_MEM16(a+48*n+18)=0x12;
            X86_MEM32(a+48*n+32)=0;
        }
        emit(e.start-1,e.end,0x40100);
        emit(e.start,e.end,0x41000);
        emit(gate,e.start-1,0x40200);
        emit(e.start,e.start,0x40400);
        emit(e.start,e.start,0x40800);
        gate=e.end+1;
    }
    if(gate)emit(gate,0xfffe,0x40200);
    X86_MEM32(a)=n+1;
    Event(base,a+48*(n+1),0x7f,uint16_t(entries[j].duration-1));
}
void Extra::AdvanceEvents(X86Context& ctx,uint8_t* base) {
    using namespace Timeline;
    if(!total)return;
    unsigned j=Current(base),t=Frame(base);
    if(j>=128||!size[j]||t>600||X86_MEM32(0xB25518)||X86_MEM8(0x99E4DC)) {
        active=~0u;last=-1;return;
    }
    if(active!=j||int(t)<last){
        active=j;played=contacts=collider=0;last=-1;
        Log(2,entries[j].motion,t,X86_MEM32(Hero+0x2c),X86_MEM32(0xB41394));
    }
    for(unsigned k=0;k<size[j];++k) {
        auto& e=cues[first[j]+k];
        if(t<e.start||(played&(1u<<k)))continue;
        played|=1u<<k;
        unsigned ok=1;
        if(e.kind==2) {
            static WeaponDeclaration point{};
            point.groundPoints[0][1]=float(e.forward);
            ok=SpawnGroundImpact(ctx,base,0,e.value,point);
        }
        Log(10+e.kind,e.motion,t,e.value,e.radius,unsigned(e.forward),ok);
    }
    last=int(t);
}
X86_EXTERN_FUNC(__imp__sub_0035CBA0);
X86_EXTERN_FUNC(__imp__sub_0035CBE0);
void TimelineSphere(X86Context& ctx,uint8_t* base) {
    using namespace Timeline;
    auto e=Window(base);
    if(!e||ctx.edi!=X86_MEM32(Extra::Hero+0x2C)||X86_MEM32(ctx.esp+4)!=2)return;
    const auto link=X86_MEM32(ctx.esp);
    if(!link)return;
    auto chain=X86_MEM32(link+0x120);
    if(!chain)return;
    const auto slot=X86_MEM32(chain+8);
    if(!slot||X86_MEM32(slot+12)!=2)return;
    const unsigned p=X86_MEM32(ctx.esp+8);
    float yaw=X86_MEMF32(0xB412C8);
    if(!p||!(yaw>=-6.29f&&yaw<=6.29f))return;
    collider=slot;
    X86_MEMF32(p)=X86_MEMF32(0xB412AC)+e->forward*Sine(yaw);
    X86_MEMF32(p+4)=X86_MEMF32(0xB412B0)+100.f;
    X86_MEMF32(p+8)=X86_MEMF32(0xB412B4)+e->forward*Sine(yaw+1.57079633f);
    X86_MEMF32(ctx.esp+12)=float(e->radius);
    // Restrict the custom contact to the one sphere whose transform we provide.
    CallGame(ctx,base,__imp__sub_0035CBE0,link,0);
    CallGame(ctx,base,__imp__sub_0035CBE0,link,1);
    CallGame(ctx,base,__imp__sub_0035CBA0,link,2);
    unsigned mask=1u<<unsigned(e-cues-first[active]);
    if(!(contacts&mask))Log(20,e->motion,Frame(base),e->radius,X86_MEM32(ctx.esp),ctx.edi);
    contacts|=mask;
}
uint32_t TimelineDamage(uint8_t* base,uint32_t actor,uint32_t victim,uint32_t amount) {
    using namespace Timeline;
    auto e=Window(base);
    if(!e||!victim||X86_MEM16(victim)!=2||!amount||amount>0x10000000)return amount;
    if(!actor||!collider)return amount;
    const auto hit=X86_MEM32(actor+0x30);
    if(hit!=collider||!(contacts&(1u<<unsigned(e-cues-first[active]))))return amount;
    auto out=uint32_t((uint64_t(amount)*e->value+50)/100);
    if(!out)out=1;
    Log(21,e->motion,Frame(base),X86_MEM32(Extra::Hero+0x2c),victim,amount,out);
    return out;
}

