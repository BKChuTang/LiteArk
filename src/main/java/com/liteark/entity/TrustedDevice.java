package com.liteark.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("trusted_device")
public class TrustedDevice {
    @TableId(type = IdType.AUTO)
    private Long id;
    private Long userId;
    private String deviceHash;
    /** 服务端签名设备令牌的哈希，客户端 header 无法伪造 */
    private String tokenDigest;
    private String deviceName;
    private String ip;
    private String clientType;
    private String createdAt;
    private String expireAt;
}
