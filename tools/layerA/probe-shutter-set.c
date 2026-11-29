#include <gphoto2/gphoto2-camera.h>
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
/* GPContextErrorFunc is (GPContext*, const char *text, void *data) -- three args, NO
   va_list: gp_context_error() formats the string before calling the callback.
   A (context,fmt,va_list,data) prototype is undefined behaviour and segfaults. */
static void on_error(GPContext *c,const char *text,void *d){(void)c;(void)d;printf("  [cam-error] %s\n",text);}
static CameraWidget *find(CameraWidget *root,const char *sec,const char *nm){
  CameraWidget *s=NULL,*w=NULL;
  gp_widget_get_child_by_name(root,sec,&s); if(!s) return NULL;
  gp_widget_get_child_by_name(s,nm,&w); return w;}
int main(void){GPContext *c=gp_context_new();gp_context_set_error_func(c,on_error,NULL);
 Camera *cam=NULL;if(gp_camera_new(&cam)<0)return 1;
 int r=gp_camera_init(cam,c);if(r<0){printf("INIT FAILED %d\n",r);return 2;}
 CameraWidget *root=NULL;r=gp_camera_get_config(cam,&root,c);if(r<0){printf("CFG %d\n",r);return 3;}
 CameraWidget *w=find(root,"capturesettings","shutterspeed");
 if(!w){printf("RESULT: shutterspeed ABSENT\n");return 5;}
 CameraWidgetType t;gp_widget_get_type(w,&t);
 printf("TYPE=%s\n",(t==GP_WIDGET_MENU)?"MENU":(t==GP_WIDGET_RADIO)?"RADIO":"OTHER");
 const char *cur=NULL;r=gp_widget_get_value(w,&cur);
 printf("CURRENT='%s' (ret=%d)\n",cur?cur:"?",r);
 int n=gp_widget_count_choices(w);printf("ADVERTISED_CHOICES=%d\n",n);
 for(int i=0;i<n&&i<12;i++){const char *ch=NULL;gp_widget_get_choice(w,i,&ch);printf("  [%d] %s\n",i,ch?ch:"?");}
 /* pick one exact advertised value that differs from current */
 const char *target=NULL;
 for(int i=0;i<n;i++){const char *ch=NULL;gp_widget_get_choice(w,i,&ch);
   if(ch&&cur&&strcmp(ch,cur)!=0){target=ch;break;}
   if(ch&&!cur){target=ch;break;}}
 if(!target){printf("RESULT: no differing advertised value found\n");return 6;}
 printf("TARGET (exact advertised)='%s'\n",target);
 r=gp_widget_set_value(w,target);printf("SET local ret=%d (%s)\n",r,gp_result_as_string(r));
 if(r==GP_OK){r=gp_camera_set_single_config(cam,"shutterspeed",w,c);
   printf("SET_SINGLE_CONFIG ret=%d (%s)\n",r,gp_result_as_string(r));}
 /* live read-back from the camera, not the cached widget */
 CameraWidget *root2=NULL;gp_camera_get_config(cam,&root2,c);
 CameraWidget *w2=find(root2,"capturesettings","shutterspeed");
 const char *back=NULL;if(w2)gp_widget_get_value(w2,&back);
 printf("READBACK='%s'  %s\n",back?back:"?",(back&&cur&&!strcmp(back,cur))?"UNCHANGED":"CHANGED");
 /* restore */
 if(cur){CameraWidget *w3=find(root2,"capturesettings","shutterspeed");
   if(w3){gp_widget_set_value(w3,cur);int rr=gp_camera_set_single_config(cam,"shutterspeed",w3,c);
     printf("RESTORE to '%s' ret=%d (%s)\n",cur,rr,gp_result_as_string(rr));}}
 gp_widget_free(root);if(root2)gp_widget_free(root2);
 gp_camera_exit(cam,c);gp_camera_free(cam);return 0;}
