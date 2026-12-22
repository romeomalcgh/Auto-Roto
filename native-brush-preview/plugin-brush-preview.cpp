#define NOMINMAX
#include <windows.h>
#include <ofxImageEffect.h>
#include <ofxMessage.h>

#include <cstdio>

#include <algorithm>
#include <vector>
#include <string>
#include <cmath>
#include <fstream>
#include <filesystem>
#include <cstring>
#include <mutex>
#include <condition_variable>
#include <thread>
#include <chrono>
#include <sstream>
#include <locale>
static OfxHost* host;
static OfxImageEffectSuiteV1* fx;
static OfxPropertySuiteV1* prop;
static OfxParameterSuiteV1* param;
static OfxMessageSuiteV1* msg;
using Effect=OfxImageEffectHandle;
using Props=OfxPropertySetHandle;
static void setHost(OfxHost*h){host=h;}
// Only log tracker stages and frame numbers, never clip paths or image data.
static void trace(const char* stage, int frame=-1){
 wchar_t dir[MAX_PATH]; DWORD len=GetTempPathW(MAX_PATH,dir);
 if(!len||len>=MAX_PATH)return;
 std::ofstream log(std::filesystem::path(dir)/L"AutoRoto-OFX-trace.log",std::ios::app);
 if(log.is_open())log<<GetTickCount64()<<" "<<stage<<" "<<frame<<"\n";
}
static bool is(const char*a,const char*b){return a&&strcmp(a,b)==0;}
static void str(Props p,const char*k,const char*v,int i=0){prop->propSetString(p,k,i,v);}
static OfxStatus describe(Effect e){
 Props p;fx->getPropertySet(e,&p);
 str(p,kOfxPropLabel,"AutoRoto Brush Preview Engine");
 str(p,kOfxImageEffectPluginPropGrouping,"AutoRoto");
 str(p,kOfxImageEffectPropSupportedContexts,kOfxImageEffectContextFilter);
 str(p,kOfxImageEffectPropSupportedContexts,kOfxImageEffectContextGeneral,1);
 str(p,kOfxImageEffectPropSupportedPixelDepths,kOfxBitDepthFloat);
 prop->propSetInt(p,kOfxImageEffectPropTemporalClipAccess,0,1);
 return kOfxStatOK;
}
static constexpr size_t kResultChunkBytes=4096;
static constexpr int kResultChunkCount=256;
static std::string resultChunkParam(int i) {
 char name[32]; std::snprintf(name,sizeof(name),"autoResultChunk%03d",i);
 return name;
}
static bool publishResult(OfxParamSetHandle ps, OfxParamHandle manifest, const std::string& value){
 const size_t split=value.find('\n');
 if(split==std::string::npos || value.compare(0,9,"AutoRoto:")!=0 || !manifest)return false;
 const std::string token=value.substr(9,split-9);
 const size_t dataStart=split+1, bytes=value.size()-dataStart;
 if(token.empty()||token.size()>64||token.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-")!=std::string::npos||!bytes||bytes>kResultChunkBytes*kResultChunkCount)return false;
 const int count=static_cast<int>((bytes+kResultChunkBytes-1)/kResultChunkBytes);
 for(int i=1;i<=count;++i){
  auto name=resultChunkParam(i);
  OfxParamHandle chunk=nullptr;
  if(param->paramGetHandle(ps,name.c_str(),&chunk,nullptr)!=kOfxStatOK||!chunk)return false;
  size_t offset=static_cast<size_t>(i-1)*kResultChunkBytes;
  auto part=token+":"+std::to_string(i)+":"+value.substr(dataStart+offset,std::min(kResultChunkBytes,bytes-offset));
  if(param->paramSetValue(chunk,part.c_str())!=kOfxStatOK)return false;
 }
 auto header="AR2:"+token+":"+std::to_string(bytes)+":"+std::to_string(count);
 return param->paramSetValue(manifest,header.c_str())==kOfxStatOK;
}
static OfxStatus context(Effect e){
 Props p;OfxParamSetHandle ps;fx->getParamSet(e,&ps);
 for(auto name:{"Source","Output"}){
 fx->clipDefine(e,name,&p);str(p,kOfxImageEffectPropSupportedComponents,kOfxImageComponentRGBA);
 if(is(name,"Source"))prop->propSetInt(p,kOfxImageEffectPropTemporalClipAccess,0,1);
 }
 fx->clipDefine(e,"Reference",&p);
 str(p,kOfxImageEffectPropSupportedComponents,kOfxImageComponentAlpha,1);
 str(p,kOfxImageEffectPropSupportedComponents,kOfxImageComponentRGBA);
 prop->propSetInt(p,kOfxImageClipPropOptional,0,1);
 prop->propSetInt(p,kOfxImageEffectPropTemporalClipAccess,0,1);
 auto add=[&](const char*type,const char*n,const char*l){
 param->paramDefine(ps,type,n,&p);str(p,kOfxPropLabel,l);prop->propSetInt(p,kOfxParamPropAnimates,0,0);prop->propSetInt(p,kOfxParamPropSecret,0,1);};
 add(kOfxParamTypeDouble2D,"subject","Subject");
 str(p,kOfxParamPropDoubleType,kOfxParamDoubleTypeXYAbsolute);
 str(p,kOfxParamPropDefaultCoordinateSystem,kOfxParamCoordinatesNormalised);
 for(int i=0;i<2;i++)prop->propSetDouble(p,kOfxParamPropDefault,i,.5);
 add(kOfxParamTypeInteger,"frames","Frames from playhead");
 prop->propSetInt(p,kOfxParamPropDefault,0,24);prop->propSetInt(p,kOfxParamPropMin,0,1);
 add(kOfxParamTypeInteger,"endFrame","Last frame (-1 uses count)");
 prop->propSetInt(p,kOfxParamPropDefault,0,-1);prop->propSetInt(p,kOfxParamPropMin,0,-1);

 add(kOfxParamTypeString,"mediaPath","Original media file");
 str(p,kOfxParamPropStringMode,kOfxParamStringIsFilePath);
 add(kOfxParamTypeInteger,"timelineStart","First Fusion frame (-1 uses playhead)");
 prop->propSetInt(p,kOfxParamPropDefault,0,-1);
 prop->propSetInt(p,kOfxParamPropMin,0,-1);
 prop->propSetInt(p,kOfxParamPropSecret,0,1);
 add(kOfxParamTypeInteger,"sourceStart","First source frame (zero-based)");
 prop->propSetInt(p,kOfxParamPropDefault,0,-1);
 prop->propSetInt(p,kOfxParamPropMin,0,-1);
 for(auto n:{"seedX","seedY"}){
  add(kOfxParamTypeDouble,n,is(n,"seedX")?"Selection X (left to right)":"Selection Y (top to bottom)");
  prop->propSetDouble(p,kOfxParamPropDefault,0,.5);prop->propSetDouble(p,kOfxParamPropMin,0,0);
  prop->propSetDouble(p,kOfxParamPropMax,0,1);
 }
 add(kOfxParamTypeString,"seedMaskPath","Optional start mask PNG");
 str(p,kOfxParamPropStringMode,kOfxParamStringIsFilePath);

 add(kOfxParamTypeString,"seedPolygon","Optional normalized start polygon");
 prop->propSetInt(p,kOfxParamPropSecret,0,1);
 prop->propSetInt(p,kOfxParamPropPersistant,0,0);
 add(kOfxParamTypeInteger,"autoRequest","AutoRoto request");
 prop->propSetInt(p,kOfxParamPropSecret,0,1);
 add(kOfxParamTypeString,"autoResult","AutoRoto result");
 prop->propSetInt(p,kOfxParamPropSecret,0,1);
 prop->propSetInt(p,kOfxParamPropPersistant,0,0);
 for(int i=1;i<=kResultChunkCount;++i){
  auto name=resultChunkParam(i);
  add(kOfxParamTypeString,name.c_str(),"AutoRoto data");
  prop->propSetInt(p,kOfxParamPropSecret,0,1);
  prop->propSetInt(p,kOfxParamPropPersistant,0,0);
 }
 add(kOfxParamTypeString,"status","Status");
 str(p,kOfxParamPropStringMode,kOfxParamStringIsLabel);
 str(p,kOfxParamPropDefault,"Ready");
 prop->propSetInt(p,kOfxParamPropPersistant,0,0);
 // Fusion does not forward a synthetic push on a secret OpenFX button.
 // Keep it non-secret but in a collapsed group, outside the normal workflow.
 add(kOfxParamTypeGroup,"engineControls","Engine controls");
 prop->propSetInt(p,kOfxParamPropSecret,0,0);
 prop->propSetInt(p,kOfxParamPropGroupOpen,0,0);
 add(kOfxParamTypePushButton,"generate","Engine trigger (use Render MultiPoly instead)");
 prop->propSetInt(p,kOfxParamPropSecret,0,0);
 str(p,kOfxParamPropParent,"engineControls");
 return kOfxStatOK;
}
struct Image{
 Props p=nullptr; int b[4]={},stride=0,channels=0;void* data=nullptr;
 Image(OfxImageClipHandle clip,double time){
 if(fx->clipGetImage(clip,time,nullptr,&p)!=kOfxStatOK){p=nullptr;return;}
 prop->propGetIntN(p,kOfxImagePropBounds,4,b);
 prop->propGetInt(p,kOfxImagePropRowBytes,0,&stride);
 char *depth=nullptr,*components=nullptr;
 prop->propGetString(p,kOfxImageEffectPropPixelDepth,0,&depth);
 prop->propGetString(p,kOfxImageEffectPropComponents,0,&components);
 if(is(depth,kOfxBitDepthFloat)){
  channels=is(components,kOfxImageComponentRGBA)?4:(is(components,kOfxImageComponentAlpha)?1:0);
  if(channels)prop->propGetPointer(p,kOfxImagePropData,0,&data);
 }
 }
 float* row(int y){return (float*)((char*)data+(long long)(y-b[1])*stride);}
 ~Image(){if(p)fx->clipReleaseImage(p);}
};

// Sample the rendered Mask Paint alpha; never use the scribble itself as a matte.
static bool sampleBrush(Effect e,int frame,std::wstring& points,std::string& error) {
 OfxImageClipHandle ref=nullptr,src=nullptr;
 if(fx->clipGetHandle(e,"Reference",&ref,nullptr)!=kOfxStatOK ||
    fx->clipGetHandle(e,"Source",&src,nullptr)!=kOfxStatOK) {
  error="Stopped: Native Brush needs a Mask Paint and a direct MediaIn";return false;
 }
 Image mask(ref,frame), source(src,frame);
 if(!mask.data || !source.data || !mask.channels || !source.channels) {
  error="Stopped: Resolve did not provide the brush or source image at the reference frame";return false;
 }
 int w=mask.b[2]-mask.b[0], h=mask.b[3]-mask.b[1];
 int sw=source.b[2]-source.b[0], sh=source.b[3]-source.b[1];
 OfxRectD mr{},sr{};
 if(fx->clipGetRegionOfDefinition(ref,frame,&mr)!=kOfxStatOK ||
    fx->clipGetRegionOfDefinition(src,frame,&sr)!=kOfxStatOK ||
    w<16||h<16||w>16384||h>16384||sw<16||sh<16||
    !std::isfinite(mr.x1+mr.x2+mr.y1+mr.y2+sr.x1+sr.x2+sr.y1+sr.y2)||
    std::abs((mr.x2-mr.x1)/(mr.y2-mr.y1)-double(w)/h)>.02||
    std::abs((sr.x2-sr.x1)/(sr.y2-sr.y1)-double(sw)/sh)>.02||
    std::abs(double(w)/h-double(sw)/sh)>.02) {
  error="Stopped: Use a full-frame Mask Paint with the same aspect ratio as MediaIn";return false;
 }
 struct Pt { double x,y; };
 std::vector<Pt> candidates;
 int step=std::max(1,std::max(w,h)/256);
 size_t painted=0, tested=0;
 for(int y=step/2;y<h;y+=step) for(int x=step/2;x<w;x+=step){
  ++tested;
  const auto* row=mask.row(y+mask.b[1]);
  if(row[x*mask.channels+mask.channels-1]>.55f){
   ++painted;
   candidates.push_back({double(x)/(w-1),1.-double(y)/(h-1)});
  }
 }
 if(!painted||painted*10>tested*8) {
  error="Stopped: Add short strokes inside the subject, not on the whole image";return false;
 }
 std::wostringstream ss;
 ss.imbue(std::locale::classic()); ss.precision(7); ss<<std::fixed;
 // Farthest point sampling spreads up to 12 prompts across multiple strokes.
 std::vector<double> dist(candidates.size(),10.);
 size_t best=candidates.size()/2;
 for(size_t n=0;n<12;++n){
  if(n)ss<<L';';
  auto p=candidates[best];
  ss<<L"1,"<<p.x<<L','<<p.y;
  double spread=0;
  for(size_t j=0;j<candidates.size();++j){
   auto dx=p.x-candidates[j].x,dy=p.y-candidates[j].y;
   dist[j]=std::min(dist[j],dx*dx+dy*dy);
   if(dist[j]>spread){spread=dist[j];best=j;}
  }
  if(spread<.0004)break;
 }
 points=ss.str();return true;
}
static std::wstring envPath(const wchar_t* key){
 DWORD n=GetEnvironmentVariableW(key,nullptr,0);
 if(!n || n>32768)return {};
 std::wstring value(n,L'\0');
 DWORD got=GetEnvironmentVariableW(key,value.data(),n);
 if(!got || got>=n)return {};
 value.resize(got);return value;
}
static std::wstring wide(const std::string& value){
 if(value.empty())return {};
 int len=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,value.data(),(int)value.size(),nullptr,0);
 if(!len)return {};
 std::wstring result(len,L'\0');
 if(!MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,value.data(),(int)value.size(),result.data(),len))return {};
 return result;
}
static std::wstring decimal(double value){
 std::wostringstream out;out.imbue(std::locale::classic());out.precision(12);out<<value;return out.str();
}
static std::wstring quote(const std::wstring& value){
 std::wstring out=L"\""; unsigned slashes=0;
 for(auto ch:value){
  if(ch==L'\\'){++slashes;continue;}
  out.append(ch==L'"'?2*slashes+1:slashes,L'\\');
  slashes=0;out+=ch;
 }
 out.append(2*slashes,L'\\');return out+L'"';
}
// No messages for Resolve itself are dispatched from this OFX action.
struct Progress{
 HWND window=nullptr,status=nullptr,button=nullptr;bool cancelled=false;
 static LRESULT CALLBACK handler(HWND hwnd,UINT m,WPARAM wp,LPARAM lp){
  auto self=reinterpret_cast<Progress*>(GetWindowLongPtrW(hwnd,GWLP_USERDATA));
  if(m==WM_NCCREATE){
   self=static_cast<Progress*>(reinterpret_cast<CREATESTRUCTW*>(lp)->lpCreateParams);
   SetWindowLongPtrW(hwnd,GWLP_USERDATA,reinterpret_cast<LONG_PTR>(self));
  }
  if(self&&(m==WM_CLOSE||(m==WM_COMMAND&&LOWORD(wp)==100))){
   self->cancelled=true;self->set(L"Cancelling AutoRoto...");return 0;
  }
  return DefWindowProcW(hwnd,m,wp,lp);
 }
 Progress(){
  HMODULE module=nullptr;
  GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                     reinterpret_cast<LPCWSTR>(&handler),&module);
  WNDCLASSW c{};c.lpfnWndProc=handler;c.hInstance=module;c.lpszClassName=L"RomoAutoRotoTrackStatus12";
  c.hCursor=LoadCursorW(nullptr,MAKEINTRESOURCEW(32512));c.hbrBackground=reinterpret_cast<HBRUSH>(COLOR_WINDOW+1);
  if(!RegisterClassW(&c)&&GetLastError()!=ERROR_CLASS_ALREADY_EXISTS)return;
  window=CreateWindowExW(WS_EX_TOPMOST|WS_EX_TOOLWINDOW,c.lpszClassName,L"AutoRoto",
                         WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU,CW_USEDEFAULT,CW_USEDEFAULT,450,125,
                         nullptr,nullptr,module,this);
  if(!window)return;
  status=CreateWindowExW(0,L"STATIC",L"Starting local tracker...",WS_CHILD|WS_VISIBLE,16,14,412,24,window,nullptr,module,nullptr);
  button=CreateWindowExW(0,L"BUTTON",L"Cancel",WS_CHILD|WS_VISIBLE|BS_PUSHBUTTON,334,47,94,26,window,reinterpret_cast<HMENU>(100),module,nullptr);
  for(auto control:{status,button})if(control)SendMessageW(control,WM_SETFONT,reinterpret_cast<WPARAM>(GetStockObject(DEFAULT_GUI_FONT)),TRUE);
  ShowWindow(window,SW_SHOWNOACTIVATE);UpdateWindow(window);
 }
 void set(const std::wstring& value){if(status&&!value.empty()){SetWindowTextW(status,value.c_str());UpdateWindow(status);}}
 void pump(){
  if(!window)return;
  MSG m; while(PeekMessageW(&m,window,0,0,PM_REMOVE)){TranslateMessage(&m);DispatchMessageW(&m);}
 }
 ~Progress(){if(window)DestroyWindow(window);}
};
struct Worker{
 HANDLE output=nullptr, process=nullptr, job=nullptr;
 std::filesystem::path resultPath;
 std::string pending,line;
 bool start(const std::vector<std::wstring>& args){
  auto local=envPath(L"LOCALAPPDATA");if(local.empty())return false;
  auto root=std::filesystem::path(local)/L"AutoRoto";
  auto python=envPath(L"AUTOROTO_PYTHON");
  std::filesystem::path exe=python.empty()?root/L"runtime"/L".venv"/L"Scripts"/L"python.exe":std::filesystem::path(python);
  auto script=root/L"runtime"/L"worker-brush-preview.py";
  if(!exe.is_absolute()||!std::filesystem::is_regular_file(exe)||!std::filesystem::is_regular_file(script))return false;
  wchar_t dir[MAX_PATH], file[MAX_PATH];DWORD len=GetTempPathW(MAX_PATH,dir);
  if(!len||len>=MAX_PATH||!GetTempFileNameW(dir,L"ART",0,file))return false;
  resultPath=file;
  job=CreateJobObjectW(nullptr,nullptr);
  JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
  limits.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
  if(!job||!SetInformationJobObject(job,JobObjectExtendedLimitInformation,&limits,sizeof(limits)))return false;
  SECURITY_ATTRIBUTES sa{sizeof(sa),nullptr,TRUE};
  HANDLE reply=nullptr;
  if(!CreatePipe(&output,&reply,&sa,4096))return false;
  HANDLE nul=CreateFileW(L"NUL",GENERIC_READ|GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE,&sa,OPEN_EXISTING,0,nullptr);
  if(nul==INVALID_HANDLE_VALUE){CloseHandle(reply);return false;}
  SIZE_T bytes=0;InitializeProcThreadAttributeList(nullptr,1,0,&bytes);
  std::vector<unsigned char> storage(bytes);
  auto attrs=reinterpret_cast<PPROC_THREAD_ATTRIBUTE_LIST>(storage.data());
  bool initialized=InitializeProcThreadAttributeList(attrs,1,0,&bytes)!=0;
  HANDLE inherited[]={reply,nul};
  bool valid=initialized&&UpdateProcThreadAttribute(attrs,0,PROC_THREAD_ATTRIBUTE_HANDLE_LIST,inherited,sizeof(inherited),nullptr,nullptr);
  STARTUPINFOEXW si{};si.StartupInfo.cb=sizeof(si);si.StartupInfo.dwFlags=STARTF_USESTDHANDLES;
  si.StartupInfo.hStdInput=nul;si.StartupInfo.hStdError=nul;si.StartupInfo.hStdOutput=reply;si.lpAttributeList=attrs;
  PROCESS_INFORMATION pi{};
  std::wstring cmd=quote(exe.wstring())+L" -u "+quote(script.wstring())+L" --result "+quote(resultPath.wstring());
  for(const auto& item:args)cmd+=L" "+quote(item);
  bool ok=valid&&CreateProcessW(exe.c_str(),cmd.data(),nullptr,nullptr,TRUE,
            EXTENDED_STARTUPINFO_PRESENT|CREATE_SUSPENDED|CREATE_NO_WINDOW,nullptr,root.c_str(),&si.StartupInfo,&pi);
  if(initialized)DeleteProcThreadAttributeList(attrs);
  CloseHandle(reply);CloseHandle(nul);
  if(!ok)return false;
  process=pi.hProcess;
  ok=AssignProcessToJobObject(job,process)!=0;
  if(ok)ok=ResumeThread(pi.hThread)!=DWORD(-1);
  if(!ok)TerminateProcess(process,ERROR_CANCELLED);
  CloseHandle(pi.hThread);return ok;
 }
 void read(Progress& progress){
  DWORD available=0; char data[4096];
  for(int iteration=0;iteration<4&&PeekNamedPipe(output,nullptr,0,nullptr,&available,nullptr)&&available;++iteration){
   DWORD got=0;if(!ReadFile(output,data,std::min<DWORD>(sizeof(data),available),&got,nullptr)||!got)break;
   pending.append(data,got);
   for(size_t newline;(newline=pending.find('\n'))!=std::string::npos;){
    line=pending.substr(0,newline);pending.erase(0,newline+1);
    if(!line.empty()&&line.back()=='\r')line.pop_back();
    if(line.size()<=192)progress.set(wide(line));else line.clear();
   }
   if(pending.size()>8192)pending.clear();
  }
 }
 bool wait(Progress& progress,std::string& error){
  ULONGLONG start=GetTickCount64(), last=start;std::string prev;
  for(;;){
   progress.pump();read(progress);
   if(line!=prev){last=GetTickCount64();prev=line;}
   if(progress.cancelled){error="Cancelled";return false;}
   DWORD state=WaitForSingleObject(process,30);
   if(state==WAIT_OBJECT_0){
    read(progress);DWORD code=1;
    if(GetExitCodeProcess(process,&code)&&code==0)return true;
    error=line.rfind("Stopped:",0)==0?line:"Stopped: local tracker failed";return false;
   }
   auto now=GetTickCount64();
   if(state==WAIT_FAILED||now-last>180000||now-start>1800000){error="Stopped: local tracker timed out";return false;}
  }
 }
 ~Worker(){
  if(job)CloseHandle(job);
  if(process){WaitForSingleObject(process,2000);CloseHandle(process);}
  if(output)CloseHandle(output);
  if(!resultPath.empty())DeleteFileW(resultPath.c_str());
 }
};
static std::string stringParam(OfxParamSetHandle ps,const char* name){
 OfxParamHandle h=nullptr;char* raw=nullptr;
 if(param->paramGetHandle(ps,name,&h,nullptr)==kOfxStatOK&&h&&param->paramGetValue(h,&raw)==kOfxStatOK&&raw)return raw;
 return {};
}
static bool generate(Effect e,double time,std::string& value,std::string& error){
 OfxParamSetHandle ps=nullptr;fx->getParamSet(e,&ps);OfxParamHandle h=nullptr;
 auto getInt=[&](const char* n,int fallback){
  int result=fallback;
  if(param->paramGetHandle(ps,n,&h,nullptr)==kOfxStatOK&&h)param->paramGetValue(h,&result);
  return result;
 };
 auto getDouble=[&](const char* n,double fallback){
  double result=fallback;
  if(param->paramGetHandle(ps,n,&h,nullptr)==kOfxStatOK&&h)param->paramGetValue(h,&result);
  return result;
 };
 const int explicitStart=getInt("timelineStart",-1);
 const int start=explicitStart<0?(int)std::round(time):explicitStart, end=getInt("endFrame",-1), mediaStart=getInt("sourceStart",-1);
 const long long count=end>=0?(long long)end-start+1:getInt("frames",24);
 auto media=wide(stringParam(ps,"mediaPath")),mask=wide(stringParam(ps,"seedMaskPath"));
 const double x=getDouble("seedX",.5), y=getDouble("seedY",.5);
 if(count<1||count>1024){error="Stopped: choose a range from 1 to 1024 frames";return false;}
 if(mediaStart<0||media.empty()){error="Stopped: choose original media and its first source frame";return false;}
 std::vector<std::wstring> args={L"--media",media,L"--source-start",std::to_wstring(mediaStart),
      L"--timeline-start",std::to_wstring(start),L"--count",std::to_wstring(count),
      L"--x",decimal(x),L"--y",decimal(y)};
 auto polygon=wide(stringParam(ps,"seedPolygon"));
 if(polygon.size()>4096){error="Stopped: invalid start polygon";return false;}
 auto pipe=polygon.find(L"|brush");
 if(pipe!=std::wstring::npos) {
  auto comma=polygon.find(L',');
  if(polygon.rfind(L"@?",0)!=0||comma==std::wstring::npos||comma>pipe){
   error="Stopped: Invalid native brush request";return false;
  }
  auto off=std::stoi(polygon.substr(2,comma-2));
  if(off<0||off>=count||start>1000000||start<-1000000){
   error="Stopped: Invalid brush reference frame";return false;
  }
  auto exclusion=polygon.substr(pipe+6);
  if(!exclusion.empty()&&exclusion[0]!=L';'){
   error="Stopped: Invalid background marker";return false;
  }
  std::wstring dots;
  if(!sampleBrush(e,start+off,dots,error))return false;
  polygon=polygon.substr(0,pipe)+L"|strokes:"+dots+exclusion;
 }
 if(!polygon.empty()){args.emplace_back(L"--polygon");args.push_back(polygon);}
 else if(!mask.empty()){args.emplace_back(L"--mask");args.push_back(mask);}
 Progress progress; Worker worker;
 if(!worker.start(args)){error="Stopped: could not start the installed AutoRoto runtime";return false;}
 if(!worker.wait(progress,error))return false;
 std::ifstream result(worker.resultPath,std::ios::binary|std::ios::ate);
 auto size=result.tellg();
 if(size<=0||size>std::streamoff(kResultChunkBytes*kResultChunkCount)){error="Stopped: mask data is missing or oversized";return false;}
 value.resize((size_t)size);result.seekg(0);
 if(!result.read(value.data(),size)){error="Stopped: could not read complete mask data";return false;}
 value="AutoRoto:"+worker.resultPath.filename().string()+"\n"+value;
 return true;
}

static OfxStatus entry(const char*a,const void*handle,Props in,Props out) try{
 auto e=(Effect)handle;
 if(is(a,kOfxActionLoad)){
 fx=(OfxImageEffectSuiteV1*)host->fetchSuite(host->host,kOfxImageEffectSuite,1);
 prop=(OfxPropertySuiteV1*)host->fetchSuite(host->host,kOfxPropertySuite,1);
 param=(OfxParameterSuiteV1*)host->fetchSuite(host->host,kOfxParameterSuite,1);
 msg=(OfxMessageSuiteV1*)host->fetchSuite(host->host,kOfxMessageSuite,1);
 return fx&&prop&&param?kOfxStatOK:kOfxStatErrMissingHostFeature;}
 if(is(a,kOfxActionDescribe))return describe(e);
 if(is(a,kOfxImageEffectActionDescribeInContext))return context(e);
 if(is(a,kOfxImageEffectActionIsIdentity)){str(out,kOfxPropName,"Source");return kOfxStatOK;}
 if(is(a,kOfxActionInstanceChanged)){
 char *n=nullptr,*reason=nullptr;prop->propGetString(in,kOfxPropName,0,&n);prop->propGetString(in,kOfxPropChangeReason,0,&reason);
 if((is(n,"generate")||is(n,"autoRequest"))&&is(reason,kOfxChangeUserEdited)){

 OfxParamSetHandle ps;fx->getParamSet(e,&ps);OfxParamHandle result;
 param->paramGetHandle(ps,"autoResult",&result,nullptr);

 double time=0;prop->propGetDouble(in,kOfxPropTime,0,&time);
 static LONG busy=0;
 if(InterlockedCompareExchange(&busy,1,0))return kOfxStatFailed;
 struct Reset{LONG* flag;~Reset(){InterlockedExchange(flag,0);}} reset{&busy};
 param->paramSetValue(result,"");
 std::string value,error;
 bool ok=generate(e,time,value,error);
 OfxParamHandle status=nullptr;param->paramGetHandle(ps,"status",&status,nullptr);

 if(ok){
 if(publishResult(ps,result,value)){if(status)param->paramSetValue(status,"Complete");trace("Host accepted chunked tracker result");return kOfxStatOK;}
 }
 if(status)param->paramSetValue(status,ok?"Stopped: host rejected result":error.c_str());
 trace(ok?"Host rejected tracker result":"Tracker aborted");
 // No nested native modal here: the inspector owns the final error message.
 return kOfxStatOK;}}
 if(is(a,kOfxImageEffectActionRender)){
 double t=0;prop->propGetDouble(in,kOfxPropTime,0,&t);
 OfxImageClipHandle src,dst;fx->clipGetHandle(e,"Source",&src,nullptr);fx->clipGetHandle(e,"Output",&dst,nullptr);
 Image s(src,t),d(dst,t);if(!s.data||!d.data||s.channels!=4||d.channels!=4||memcmp(s.b,d.b,sizeof(s.b)))return kOfxStatFailed;
 for(int y=s.b[1];y<s.b[3];y++)memcpy(d.row(y),s.row(y),(s.b[2]-s.b[0])*16ull);
 return kOfxStatOK;}
 return kOfxStatReplyDefault;
}catch(...){return kOfxStatFailed;}
static OfxPlugin plugin={kOfxImageEffectPluginApi,1,"com.romo.autoroto.brushpreview",1,0,setHost,entry};
extern "C" __declspec(dllexport) int OfxGetNumberOfPlugins(){return 1;}
extern "C" __declspec(dllexport) OfxPlugin* OfxGetPlugin(int i){return i?nullptr:&plugin;}












