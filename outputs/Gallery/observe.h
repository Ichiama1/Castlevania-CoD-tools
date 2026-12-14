extern "C" {
__declspec(dllimport) void* __stdcall CreateFileW(const wchar_t*, unsigned, unsigned,void*,unsigned,unsigned,void*);
__declspec(dllimport) int __stdcall WriteFile(void*,const void*,unsigned,unsigned*,void*);
__declspec(dllimport) unsigned long long __stdcall GetTickCount64();
}
namespace {
struct Seen { unsigned mixer, clip, id, tick; unsigned long long last; };
static Seen seen[1024];
static void* logFile;
// Invoked after the native loop/clamp logic and before channel evaluation.
void observe(uint8_t* base, unsigned mixer, unsigned clip, unsigned tick) {
    auto& prev = seen[((mixer>>3)^(clip>>7))&1023];
    auto time=GetTickCount64();
    if(prev.clip==clip && prev.mixer==mixer && time-prev.last<350 && tick>=prev.tick) {
        prev.tick=tick;
        return;
    }
    // Same directory as the port's reverse lookup at 0x36270.
    unsigned id=0;
    for(unsigned i=0;i<128 && !id;++i){
        unsigned node=X86_MEM32(0x99A454u+i*4);
        for(unsigned n=0;node && n<1024;++n){
            if(X86_MEM32(node+8)==clip){id=X86_MEM32(node+4);break;}
            node=X86_MEM32(node);
        }
    }
    prev={mixer,clip,id,tick,time};
    if(!logFile) logFile=CreateFileW(L"gallery.bin",0x40000000,1|2,nullptr,2,0x80,nullptr);
    if(logFile && logFile!=(void*)-1) {
        unsigned data[]={0x31474143u,unsigned(time),mixer,id,tick,X86_MEM32(clip+4)};
        unsigned written=0;
        WriteFile(logFile,data,sizeof(data),&written,nullptr);
    }
}
}
