#include <gphoto2/gphoto2-camera.h>
#include <stdio.h>
#include <string.h>
/* GPContextErrorFunc is (GPContext*, const char *text, void *data): three args, NO
   va_list. gp_context_error() formats before invoking the callback. */
static void on_error(GPContext *c,const char *t,void *d){(void)c;(void)d;printf("  [cam-error] %s\n",t);}
static CameraWidget*find(CameraWidget*r,const char*s,const char*n){CameraWidget*a=NULL,*w=NULL;
  gp_widget_get_child_by_name(r,s,&a);if(!a)return NULL;gp_widget_get_child_by_name(a,n,&w);return w;}
/* section/name pairs to exercise: one exact advertised value each, then restore */
static const char *T[][2]={{"capturesettings","shutterspeed"},{"imgsettings","iso"},
                           {"capturesettings","aperture"},{"capturesettings","exposurecompensation"}};
int main(void){GPContext *c=gp_context_new();gp_context_set_error_func(c,on_error,NULL);
 Camera *cam=NULL;if(gp_camera_new(&cam)<0)return 1;
 if(gp_camera_init(cam,c)<0){printf("INIT FAILED\n");return 2;}
 for(int k=0;k<4;k++){
  CameraWidget *root=NULL;
  if(gp_camera_get_config(cam,&root,c)<0){printf("CFG FAIL\n");continue;}
  CameraWidget *w=find(root,T[k][0],T[k][1]);
  if(!w){printf("\n%s/%s: ABSENT\n",T[k][0],T[k][1]);gp_widget_free(root);continue;}
  const char *curp=NULL;gp_widget_get_value(w,&curp);
  char cur[64]; snprintf(cur,sizeof(cur),"%s",curp?curp:"");   /* COPY: curp aliases widget storage */
  int n=gp_widget_count_choices(w);
  const char *tgt=NULL;
  for(int i=0;i<n;i++){const char *ch=NULL;gp_widget_get_choice(w,i,&ch);
    if(ch&&strcmp(ch,cur)!=0){tgt=ch;break;}}
  printf("\n%s/%s: current='%s' choices=%d target='%s'\n",T[k][0],T[k][1],cur,n,tgt?tgt:"(none)");
  if(!tgt){gp_widget_free(root);continue;}
  int r=gp_widget_set_value(w,tgt);
  if(r==GP_OK) r=gp_camera_set_single_config(cam,T[k][1],w,c);
  printf("  SET '%s' -> ret=%d (%s)\n",tgt,r,gp_result_as_string(r));
  gp_widget_free(root);
  /* fresh read-back straight from the camera */
  CameraWidget *r2=NULL;gp_camera_get_config(cam,&r2,c);
  CameraWidget *w2=r2?find(r2,T[k][0],T[k][1]):NULL;
  const char *bp=NULL;if(w2)gp_widget_get_value(w2,&bp);
  printf("  READBACK='%s' -> %s\n",bp?bp:"?",(bp&&!strcmp(bp,cur))?"NOT APPLIED":"APPLIED/other");
  /* restore only if the write actually landed */
  if(bp&&strcmp(bp,cur)!=0&&w2){char want[64];snprintf(want,sizeof(want),"%s",cur);
    int rr=gp_widget_set_value(w2,want);
    if(rr==GP_OK)rr=gp_camera_set_single_config(cam,T[k][1],w2,c);
    printf("  RESTORE '%s' -> ret=%d (%s)\n",want,rr,gp_result_as_string(rr));}
  else printf("  RESTORE: not needed (value never changed)\n");
  if(r2)gp_widget_free(r2);}
 gp_camera_exit(cam,c);gp_camera_free(cam);return 0;}
