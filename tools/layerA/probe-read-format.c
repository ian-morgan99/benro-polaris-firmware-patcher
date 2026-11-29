#include <gphoto2/gphoto2-camera.h>
#include <stdio.h>
static CameraWidget*find(CameraWidget*r,const char*s,const char*n){CameraWidget*a=NULL,*w=NULL;gp_widget_get_child_by_name(r,s,&a);if(!a)return NULL;gp_widget_get_child_by_name(a,n,&w);return w;}
static void show(CameraWidget*root,const char*sec,const char*nm){
  CameraWidget*w=find(root,sec,nm); if(!w){printf("%s/%s: ABSENT\n",sec,nm);return;}
  CameraWidgetType t;gp_widget_get_type(w,&t); const char*v=NULL;
  if(t==GP_WIDGET_MENU||t==GP_WIDGET_RADIO||t==GP_WIDGET_TEXT) gp_widget_get_value(w,&v);
  int n=gp_widget_count_choices(w);
  printf("%s/%s type=%d current='%s' choices=%d\n",sec,nm,t,v?v:"(nonstr)",n);
  for(int i=0;i<n&&i<8;i++){const char*c=NULL;gp_widget_get_choice(w,i,&c);printf("    [%d] %s\n",i,c?c:"?");}}
int main(void){GPContext*c=gp_context_new();Camera*cam=NULL;
 if(gp_camera_new(&cam)<0)return 1;
 if(gp_camera_init(cam,c)<0){printf("INIT FAILED\n");return 2;}
 CameraWidget*r=NULL;gp_camera_get_config(cam,&r,c);
 show(r,"status","imageformat"); show(r,"status","imagequality");
 gp_widget_free(r);gp_camera_exit(cam,c);gp_camera_free(cam);return 0;}
