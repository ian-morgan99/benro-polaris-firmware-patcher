#include <gphoto2/gphoto2-camera.h>
#include <stdio.h>
static CameraWidget*find(CameraWidget*r,const char*s,const char*n){CameraWidget*a=NULL,*w=NULL;gp_widget_get_child_by_name(r,s,&a);if(!a)return NULL;gp_widget_get_child_by_name(a,n,&w);return w;}
int main(void){GPContext*c=gp_context_new();Camera*cam=NULL;if(gp_camera_new(&cam)<0)return 1;
 if(gp_camera_init(cam,c)<0){printf("INIT FAILED\n");return 2;}
 CameraWidget*r=NULL;gp_camera_get_config(cam,&r,c);
 const char*p;
 gp_widget_get_value(find(r,"capturesettings","shutterspeed"),&p);printf("shutterspeed=%s\n",p?p:"?");
 gp_widget_get_value(find(r,"imgsettings","iso"),&p);printf("iso=%s\n",p?p:"?");
 gp_widget_get_value(find(r,"capturesettings","aperture"),&p);printf("aperture=%s\n",p?p:"?");
 gp_widget_get_value(find(r,"capturesettings","exposurecompensation"),&p);printf("expcomp=%s\n",p?p:"?");
 gp_widget_free(r);gp_camera_exit(cam,c);gp_camera_free(cam);return 0;}
