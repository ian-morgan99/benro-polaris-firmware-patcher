#include <gphoto2/gphoto2-camera.h>
#include <stdio.h>
#include <time.h>
/* Build with the PRODUCTION flags or preview returns -6 as a build artifact:
   meson setup -Dcamlibs=ptp2,directory -Dpentax_research_capture=true
   See README.md "Use production flags or your results are wrong". */
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec/1e9;}
int main(void){GPContext*c=gp_context_new();Camera*cam=NULL;
 if(gp_camera_new(&cam)<0)return 1;
 double t0=now(); int r=gp_camera_init(cam,c); double t1=now();
 printf("INIT: ret=%d elapsed=%.2fs\n",r,t1-t0);
 if(r<0)return 2;
 for(int i=1;i<=3;i++){CameraWidget*root=NULL;double a=now();
   int rr=gp_camera_get_config(cam,&root,c); double b=now();
   printf("GET_CONFIG #%d: ret=%d elapsed=%.2fs\n",i,rr,b-a); if(root)gp_widget_free(root);}
 /* preview streams to the HOST; writes nothing to the camera card */
 CameraFile *cf=NULL; gp_file_new(&cf);
 if(cf){double a=now(); int pr=gp_camera_capture_preview(cam,cf,c); double b=now();
   const char *dat=NULL; unsigned long sz=0; gp_file_get_data_and_size(cf,&dat,&sz);
   printf("PREVIEW: ret=%d (%s) elapsed=%.2fs bytes=%ld\n",pr,gp_result_as_string(pr),b-a,sz);
   if(pr==GP_OK&&sz>0){gp_file_save(cf,"/tmp/preview.jpg");printf("  saved /tmp/preview.jpg\n");}
   gp_file_free(cf);}
 gp_camera_exit(cam,c);gp_camera_free(cam);return 0;}
