#include <gphoto2/gphoto2-camera.h>
#include <stdio.h>
#include <stdarg.h>
/* GPContextErrorFunc is (GPContext*, const char *text, void *data): three args, NO va_list.
   gp_context_error() formats the string BEFORE invoking the callback, so a
   (context,fmt,va_list,data) prototype is undefined behaviour and segfaults. */
static void on_error(GPContext *c,const char *text,void *d){(void)c;(void)d;printf("  [cam-error] %s\n",text);}
int main(void){GPContext *c=gp_context_new();gp_context_set_error_func(c,on_error,NULL);
 Camera *cam=NULL;if(gp_camera_new(&cam)<0)return 1;
 int r=gp_camera_init(cam,c);if(r<0){printf("INIT FAILED %d\n",r);return 2;}
 CameraWidget *root=NULL;r=gp_camera_get_config(cam,&root,c);if(r<0){printf("CFG %d\n",r);return 3;}
 CameraWidget *act=NULL,*w=NULL;
 gp_widget_get_child_by_name(root,"actions",&act);
 gp_widget_get_child_by_name(act,"autofocusdrive",&w);
 if(!w){printf("widget ABSENT\n");return 5;}
 int val=0;gp_widget_get_value(w,&val);printf("BEFORE value=%d\n",val);
 int one=1;r=gp_widget_set_value(w,&one);printf("SET local ret=%d (%s)\n",r,gp_result_as_string(r));
 r=gp_camera_set_single_config(cam,"autofocusdrive",w,c);
 printf("SET_SINGLE_CONFIG(autofocusdrive) ret=%d (%s)\n",r,gp_result_as_string(r));
 printf("VERDICT: %s\n",(r==GP_OK)?"AF trigger ACCEPTED by camera":"AF trigger NOT accepted");
 gp_widget_free(root);gp_camera_exit(cam,c);gp_camera_free(cam);return 0;}
