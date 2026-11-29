#include <stdio.h>
int pentax_wff_payload_is_valid(const unsigned char *payload, unsigned long size);
int main(void){
  /* exact 6-byte value the K-1 II returned for GetDevicePropValue(0xd01b) */
  unsigned char k1ii[6] = {0x02,0x50,0x03,0x00,0x01,0x01};
  /* a synthetic 10-byte payload that satisfies the driver's own framing rule */
  unsigned char good10[10]= {0x06,0x00,0x00,0x00,0x02,0x02,0x00,0x02,0x00,0x00};
  printf("K-1 II real payload, size=6 : valid=%d\n", pentax_wff_payload_is_valid(k1ii,6));
  printf("synthetic well-formed size=10: valid=%d\n", pentax_wff_payload_is_valid(good10,10));
  printf("same bytes truncated to 9    : valid=%d\n", pentax_wff_payload_is_valid(good10,9));
  printf("byte0=0x%02x, size-4 for size 6 = %d -> framing rule would PASS at size 6\n",
         k1ii[0], 6-4);
  return 0;}
