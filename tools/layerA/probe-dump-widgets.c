#include <gphoto2/gphoto2-camera.h>
#include <stdio.h>
#include <string.h>
static void walk(CameraWidget *w,const char *path,int depth){
  CameraWidgetType t; if(gp_widget_get_type(w,&t)<0)return;
  if(depth>0&&strstr(path,"shutter")){const char*v=NULL;int iv=-999;
    if(t==GP_WIDGET_MENU||t==GP_WIDGET_RADIO||t==GP_WIDGET_TEXT)gp_widget_get_value(w,&v);
    else gp_widget_get_value(w,&iv);
    printf("  FOUND %s type=%d value='%s' choices=%d\n",path,t,(t==GP_WIDGET_MENU||t==GP_WIDGET_RADIO||t==GP_WIDGET_TEXT)?(v?v:"?"):(iv==-999?"?":(char)"int"),gp_widget_count_choices(w));}
  if(t==GP_WIDGET_SECTION||depth==0){int n=gp_widget_count_children(w);
    for(int i=0;i<n;i++){CameraWidget *ch=NULL;const char *cn=NULL;
      if(gp_widget_get_child(w,i,&ch)<0||!ch)continue;
      if(gp_widget_get_name(ch,&cn)<0||!cn)continue;
      char full[768]; if(depth==0)snprintf(full,sizeof(full),"%s",cn);else snprintf(full,sizeof(full),"%s/%s",path,cn);
      printf("W %-46s type=%d\n",full,t);
      walk(ch,full,depth+1);}}}
int main(void){GPContext *c=gp_context_new();Camera *cam=NULL;
 if(gp_camera_new(&cam)<0)return 1;
 if(gp_camera_init(cam,c)<0){printf("INIT FAILED\n");return 2;}
 CameraWidget *root=NULL;if(gp_camera_get_config(cam,&root,c)<0){printf("CFG FAIL\n");return 3;}
 walk(root,"",0);
 gp_widget_free(root);gp_camera_exit(cam,c);gp_camera_free(cam);return 0;}
