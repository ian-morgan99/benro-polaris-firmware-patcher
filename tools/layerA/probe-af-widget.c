#include <gphoto2/gphoto2-camera.h>
#include <stdio.h>
static const char *tname(int t){switch(t){case GP_WIDGET_SECTION:return "SECTION";case GP_WIDGET_TEXT:return "TEXT";case GP_WIDGET_RANGE:return "RANGE";case GP_WIDGET_TOGGLE:return "TOGGLE";case GP_WIDGET_RADIO:return "RADIO";case GP_WIDGET_MENU:return "MENU";case GP_WIDGET_BUTTON:return "BUTTON";case GP_WIDGET_DATE:return "DATE";default:return "OTHER";}}
int main(void){GPContext *c=gp_context_new();Camera *cam=NULL;
 if(gp_camera_new(&cam)<0)return 1;
 int r=gp_camera_init(cam,c); if(r<0){printf("INIT FAILED %d\n",r);return 2;}
 CameraWidget *root=NULL; r=gp_camera_get_config(cam,&root,c); if(r<0){printf("CFG %d\n",r);return 3;}
 CameraWidget *act=NULL,*w=NULL;
 gp_widget_get_child_by_name(root,"actions",&act);
 if(!act){printf("no actions section\n");return 4;}
 gp_widget_get_child_by_name(act,"autofocusdrive",&w);
 if(!w){printf("RESULT: autofocusdrive ABSENT\n");gp_widget_free(root);return 5;}
 int t=-1; gp_widget_get_type(w,&t);
 const char *lbl=NULL; gp_widget_get_label(w,&lbl);
 printf("RESULT: autofocusdrive PRESENT type=%s label='%s'\n",tname(t),lbl?lbl:"?");
 gp_widget_free(root); gp_camera_exit(cam,c); gp_camera_free(cam); return 0;}
